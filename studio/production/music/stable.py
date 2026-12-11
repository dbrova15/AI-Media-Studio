"""Кеш і сховище спроб для Stable Audio 3 Medium."""

from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import tempfile
from uuid import uuid4

from ..runtime import ROOT, file_hash, file_lock, key, read_json, run, write_json
from .engines import LICENSE, STABLE, STABLE_PROFILE
from .quality import inspect_audio
from .stable_runtime import WORKER, StableWorker, python_path, runtime_paths


RAW = "Raw.wav"
MASTER = "Master.wav"
ANALYSIS = "Analysis.json"


def atomic_json(path, value):
    staging = path.with_suffix(".pending")
    write_json(staging, value)
    staging.replace(path)


def checked_result(folder):
    try:
        record = read_json(folder / "result.json")
        for kind in ("original", "wav", "analysis"):
            path = folder / record[kind]
            if path.parent != folder or file_hash(path) != record["sha256"][kind]:
                return None
    except (KeyError, OSError, ValueError):
        return None
    return record


def write_result(request, folder, profile, worker):
    attempt_id = uuid4().hex
    attempt = folder / "attempts" / attempt_id
    attempt.mkdir(parents=True)
    when = datetime.now(timezone.utc).isoformat()
    state = {"id": attempt_id, "state": "running", "created_at": when, "parameters": request}
    label = attempt / "job.json"
    atomic_json(label, state)
    try:
        with tempfile.TemporaryDirectory(prefix=".take-", dir=folder) as temporary:
            stage = Path(temporary)
            generation = worker.execute(request, stage, attempt)
            quality = inspect_audio(stage / MASTER)
            result = {
                "engine": STABLE, "source": "Локальний Stable Audio 3 Medium", "license": LICENSE,
                "model": {"id": profile["model"], "repo": profile["repo"], "revision": profile["revision"],
                          "sha256": profile["weights_sha256"], "text_encoder_sha256": profile["text_encoder_sha256"]},
                "runtime": {**generation["runtime"], "worker_sha256": file_hash(WORKER),
                            "code_revision": profile["code_revision"], "backend": profile["backend"],
                            "lockfile_sha256": profile["lockfile_sha256"]},
                "parameters": {**request, "batch_size": 1}, "created_at": when,
                "prompt_id": attempt_id, "quality": quality, "original": RAW, "wav": MASTER, "analysis": ANALYSIS,
                "sha256": {kind: file_hash(stage / name) for kind, name in
                           (("original", RAW), ("wav", MASTER), ("analysis", ANALYSIS))},
                "attempt": str(attempt.relative_to(folder)), "generation_seconds": generation["generation_seconds"],
                "telemetry": {name: value for name, value in generation.items() if name not in ("ok", "runtime")},
            }
            for file in (RAW, MASTER, ANALYSIS):
                (stage / file).replace(folder / file)
            atomic_json(folder / "result.json", result)
        state.update(state="completed", worker_pid=worker.worker_pid, worker_log=str(worker.log))
    except BaseException as error:
        state.update(state="cancelled" if isinstance(error, KeyboardInterrupt) else "failed",
                     worker_pid=worker.worker_pid, worker_log=str(worker.log),
                     error_type=type(error).__name__, error=str(error))
        raise
    finally:
        atomic_json(label, state)
    return result


def materialize(result, folder, hit):
    return {**result, "cached": hit,
            **{kind: str(folder / result[kind]) for kind in ("original", "wav", "analysis", "attempt")}}


def repair_master(folder, source):
    try:
        result = read_json(source / "result.json")
        original = source / RAW
        if result["original"] != RAW or file_hash(original) != result["sha256"]["original"]:
            return None
    except (KeyError, OSError, ValueError):
        return None
    python = python_path(runtime_paths()[0])
    if not python.is_file():
        raise FileNotFoundError("Встановлений Python Medium потрібен, щоб відновити Master і аналіз із Raw.")
    with tempfile.TemporaryDirectory(prefix=".rebuild-", dir=folder) as temporary:
        stage = Path(temporary)
        shutil.copyfile(original, stage / RAW)
        run([python, "-X", "utf8", "-B", "-c",
             "from pathlib import Path; import sys; "
             "from studio.production.music.stable_quality import analyze; analyze(Path(sys.argv[1]))",
             stage], cwd=ROOT)
        result["quality"] = inspect_audio(stage / MASTER)
        for kind, name in (("wav", MASTER), ("analysis", ANALYSIS)):
            result["sha256"][kind] = file_hash(stage / name)
            (stage / name).replace(folder / name)
        if folder != source:
            (stage / RAW).replace(folder / RAW)
            result["attempt"] = str(source / result["attempt"])
        atomic_json(folder / "result.json", result)
    return result


def indexed_raw(index, namespace, result_key):
    try:
        entry = read_json(index)["folder"]
    except (KeyError, OSError, ValueError):
        return None
    if isinstance(entry, str) and re.fullmatch(r"[0-9a-f]{64}", entry) and entry != result_key:
        return namespace / entry
    return None


def index_raw(index, result_key):
    index.parent.mkdir(exist_ok=True)
    pending = index.with_name(f"{index.stem}-{uuid4().hex}.pending")
    write_json(pending, {"folder": result_key})
    pending.replace(index)


def synthesize_stable(request, cache, worker=None):
    if worker is None:
        with StableWorker() as local:
            return synthesize_stable(request, cache, local)
    profile = worker.profile
    identity = {name: value for name, value in request.items() if name != "reference"}
    raw_key = key([identity, profile["revision"], profile["weights_sha256"], profile["text_encoder_sha256"],
                   profile["code_revision"], profile["lockfile_sha256"], profile["torch"], profile["flash_attention"]])
    analysis_code = Path(__file__).with_name("stable_quality.py")
    worker_hash = file_hash(WORKER)
    result_key = key([raw_key, profile["master_filter"], worker_hash, file_hash(analysis_code)])
    namespace = Path(cache).resolve() / STABLE
    folder = namespace / result_key
    lock = folder / ".lock"
    index = namespace / "raw-index" / f"{key([raw_key, worker_hash])}.json"
    with file_lock(lock, profile["timeout_seconds"] + 30):
        cached = checked_result(folder)
        if cached is None:
            cached = repair_master(folder, folder)
        if cached is None and (source := indexed_raw(index, namespace, result_key)) is not None:
            cached = repair_master(folder, source)
    if cached is not None:
        if not index.is_file():
            index_raw(index, result_key)
        return materialize(cached, folder, True)

    worker.reserve()
    with file_lock(lock, profile["timeout_seconds"] + 30):
        cached = checked_result(folder)
        if cached is not None:
            return materialize(cached, folder, True)
        result = write_result(request, folder, profile, worker)
        index_raw(index, result_key)
    return materialize(result, folder, False)
