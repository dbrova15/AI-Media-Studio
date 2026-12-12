"""Послідовний порівняльний прогін із відновленням за контрольними сумами."""

from pathlib import Path
from uuid import uuid4

from ..runtime import file_lock, key, read_json, write_json
from .export import export_pack
from .generation import create_asset, prepare
from .library import Library
from .models import profile_for, worker_for
from .report import comparison_summary, render_reports


SMOKE_PROFILES = (("medium", "cuda"), ("small-sfx", "cpu"), ("small-sfx", "cuda"))


def validate_plan(plan):
    cases, seeds = plan["cases"], plan["seeds"]
    if not isinstance(cases, list) or not cases or len({row["id"] for row in cases}) != len(cases):
        raise ValueError("Вкажіть сценарії з унікальними id.")
    if not isinstance(seeds, list) or len(seeds) < 2 or len(set(seeds)) != len(seeds):
        raise ValueError("Потрібні принаймні два різні seed.")
    if not isinstance(plan["project"], str) or not plan["project"]:
        raise ValueError("Потрібна назва проєкту.")


def checkpoint(path, progress):
    temporary = path.with_suffix(".pending")
    write_json(temporary, progress)
    temporary.replace(path)


def reusable_records(library, signature):
    candidates = (row for row in library.records() if row.get("benchmark_plan") == signature and row["status"] == "draft")
    result = {}
    for record in sorted(candidates, key=lambda row: row["created_at"]):
        try:
            for kind in ("raw", "master", "analysis"):
                library.artifact(record, kind)
        except (OSError, ValueError):
            continue
        result[record["benchmark_job"]] = record
    return result


def resolution(library, row, record):
    telemetry = record["telemetry"]
    load_peak = telemetry["runtime"]["load_peak_vram_mib"] if telemetry["load_seconds"] else None
    vram = [v for v in (telemetry["peak_reserved_vram_mib"], load_peak) if v is not None]
    row.update(status="ok", asset_id=record["id"], raw=str(library.artifact(record, "raw")),
               master=str(library.artifact(record, "master")), sha256=record["sha256"],
               master_seconds=record["seconds"], analysis=read_json(library.artifact(record, "analysis")),
               **{name: telemetry[name] for name in ("load_seconds", "generation_seconds", "synthesis_seconds",
                                                    "decode_seconds", "actual_seconds", "write_seconds", "runtime")},
               peak_vram_reserved_mib=max(vram) if vram else None,
               peak_ram_worker_mib=record["resources"].get("comfy_ram_mib"),
               peak_ram_system_mib=record["resources"].get("system_ram_mib"),
               peak_vram_system_mib=record["resources"].get("gpu_vram_mib"),
               resource_errors=record.get("resource_errors", []), wall_seconds=record.get("wall_seconds"),
               attempt=record["attempt"])


def requests_for(library, plan, stage, rows, model, device, signature):
    for case, seeds in rows:
        request = {name: case[name] for name in ("name", "category", "prompt", "duration")}
        request.update(description=case["id"], project=plan["project"], seeds=seeds,
                       model=model, device=device, steps=plan["steps"], tags=["benchmark", stage])
        group = key([signature, stage, case["id"], model, device])[:32]
        for item in prepare(library, request, Path.cwd(), group_id=group):
            job = key([group, item["seed"]])
            yield case["id"], job, {**item, "benchmark_plan": signature, "benchmark_job": job}


def run_profile(library, plan, stage, cases, model, device, signature, metrics_path, metrics, existing):
    results = []
    profile = profile_for(model, device)
    with worker_for(model, device) as worker:
        failure = None
        for case_id, job, item in requests_for(library, plan, stage, cases, model, device, signature):
            row = {"stage": stage, "case": case_id, "model": model, "device": device, "seed": item["seed"],
                   "prompt": item["prompt"], "requested_seconds": item["parameters"]["duration"],
                   "steps": item["parameters"]["steps"], "revision": profile["revision"]}
            try:
                if job in existing:
                    resolution(library, row, existing[job])
                elif failure is not None:
                    row.update(status="pending", reason=failure)
                else:
                    attempt = library.root / ".attempts" / job / uuid4().hex
                    row["attempt"] = str(attempt)
                    resolution(library, row, create_asset(library, item, worker, attempt=attempt))
            except (OSError, RuntimeError, ValueError) as error:
                failure = str(error)
                row.update(status="error", reason=failure)
            metrics[job] = row
            checkpoint(metrics_path, metrics)
            results.append(row)
    return results


def run_benchmark(plan_file, report_dir, media_dir, *, smoke_only=False, allow_partial=False):
    plan = read_json(plan_file)
    validate_plan(plan)
    versions = [profile_for(*slot)["revision"] for slot in SMOKE_PROFILES]
    signature = key([plan, versions])
    root = Path(media_dir).resolve()
    report_dir = Path(report_dir).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    library = Library(root / "library")
    metrics_path = report_dir / f".progress-{signature[:12]}.json"
    case = next((row for row in plan["cases"] if row["id"] == plan["smoke_test_case"]), None)
    if case is None:
        raise ValueError("smoke_test_case має посилатися на наявний сценарій.")
    with file_lock(report_dir / ".benchmark.lock", 2):
        existing = reusable_records(library, signature)
        metrics = read_json(metrics_path) if metrics_path.is_file() else {}
        smoke = {slot: run_profile(library, plan, "smoke", [(case, plan["seeds"][:2])], *slot,
                                   signature, metrics_path, metrics, existing) for slot in SMOKE_PROFILES}
        small = [slot for slot in SMOKE_PROFILES[1:] if all(row["status"] == "ok" for row in smoke[slot])]
        preferred = min(small, key=lambda slot: smoke[slot][-1]["generation_seconds"]) if small else None
        medium = all(row["status"] == "ok" for row in smoke[SMOKE_PROFILES[0]])
        selected = ([SMOKE_PROFILES[0]] if medium else []) + ([preferred] if preferred else [])
        if not smoke_only and (len(selected) == 2 or allow_partial):
            for model, device in selected:
                rows = [(entry, plan["seeds"]) for entry in plan["cases"]]
                run_profile(library, plan, "comparison", rows, model, device, signature, metrics_path, metrics, existing)
        completed = [r for r in metrics.values() if r["stage"] == "comparison" and r["status"] == "ok"
                     and (r["model"], r["device"]) in selected]
        sample_set = completed or [r for rows in smoke.values() for r in rows if r["status"] == "ok"]
        pack = package(library, root, sample_set) if sample_set else None
        expected = len(plan["cases"]) * len(plan["seeds"]) * 2
        result = {"schema_version": 1, "plan_signature": signature, "expected": expected, "completed": len(completed),
                  "status": "ok" if len(completed) == expected else "partial",
                  "preferred_small_device": preferred[1] if preferred else None,
                  "godot_pack": str(pack) if pack else None, "media_directory": str(root),
                  "runs": list(metrics.values()), "comparison_summary": comparison_summary(completed)}
        checkpoint(report_dir / "benchmarks.json", result)
        render_reports(report_dir, plan, result)
    return {name: value for name, value in result.items() if name != "runs"}


def package(library, root, rows):
    groups = []
    for model, device, case in sorted({(r["model"], r["device"], r["case"]) for r in rows}):
        prefix = model.replace("-", "_")
        variants = [r for r in rows if (r["model"], r["device"], r["case"]) == (model, device, case)]
        groups.append({"basename": f"{prefix}_{device}_{case}", "ids": [r["asset_id"] for r in variants]})
    target = root / f"godot-{key(groups)[:12]}"
    if not target.is_dir():
        export_pack(library, {"assets": groups}, target)
    return target
