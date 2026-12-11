"""Один фактичний API-прогін ComfyUI з вимірюванням ресурсів."""

import argparse
import csv
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from studio.cli import ROOT, prepare_workflow
from studio.comfy_client import ComfyClient, ComfyError

from .resource_monitor import ResourceMonitor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", type=Path)
    parser.add_argument("--server-pid", type=int, required=True)
    parser.add_argument("--prompt")
    parser.add_argument("--set", action="append", default=[], metavar="NODE.FIELD=JSON")
    parser.add_argument("--image", action="append", default=[], metavar="NODE=PATH")
    parser.add_argument("--timeout", type=float, default=1200)
    args = parser.parse_args()
    client = ComfyClient()
    now = datetime.now(timezone.utc)
    folder = ROOT / "runs" / "benchmarks" / f"{now:%Y%m%d-%H%M%S}-{args.workflow.stem}-{uuid4().hex[:6]}"
    folder.mkdir(parents=True, exist_ok=False)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.info("Артефакти вимірювання %s", folder)
    report = {"workflow": args.workflow.stem, "started_utc": now.isoformat(), "status": "error"}
    monitor = ResourceMonitor(args.server_pid)
    with monitor:
        start = time.monotonic()
        try:
            runtime = client.status()
            report["comfyui_version"] = runtime["system"]["comfyui_version"]
            if any(client.queue().values()):
                raise ComfyError("Бенчмарк очікує порожню чергу ComfyUI.")
            graph = prepare_workflow(client, args)
            (folder / "submitted.json").write_text(json.dumps(graph, indent=2, ensure_ascii=False), encoding="utf-8")
            submitted = time.monotonic()
            report["prompt_id"] = client.submit(graph)
            result = client.wait(report["prompt_id"], timeout=args.timeout, interval=0.75)
            report["api_seconds"] = round(time.monotonic() - submitted, 3)
            (folder / "history.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
            report["files"] = [str(path) for path in client.download(result, folder / "results")]
            report["status"] = "success"
        except (ComfyError, OSError, ValueError) as exc:
            report["error"] = str(exc)
            logging.error("%s", exc)
        finally:
            report["duration_seconds"] = round(time.monotonic() - start, 3)
    report["peak_sample"] = monitor.peaks()
    report["baseline"] = monitor.samples[0]
    report["resource_errors"] = sorted(monitor.errors)
    columns = ("seconds", "gpu_vram_mib", "comfy_ram_mib", "system_ram_mib")
    with (folder / "resources.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(monitor.samples)
    serialized = json.dumps(report, indent=2, ensure_ascii=False)
    (folder / "result.json").write_text(serialized + "\n", encoding="utf-8")
    print(serialized)
    return int(report["status"] != "success")


if __name__ == "__main__":
    raise SystemExit(main())
