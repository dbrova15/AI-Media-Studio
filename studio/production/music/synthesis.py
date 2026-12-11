"""Локальна черга ACE-Step, відновлення та кеш вихідного звуку."""

from functools import lru_cache
from pathlib import Path
import tempfile
from urllib.error import HTTPError
from uuid import uuid4

from studio.comfy_client import ComfyClient, ComfyError, set_inputs
from ..runtime import file_hash, file_lock, key, read_json, write_json
from .engines import ACE, STABLE, engine_for, stable_parameters
from .profile import GRAPH, graph_for, model_record, parameters
from .quality import inspect_audio, make_wav


TIMEOUT = 900
MODEL_ROOT = Path(r"D:\AI\ComfyUI_windows_portable\ComfyUI\models")


@lru_cache(maxsize=4)
def model_digest(path, size, modified):
    return file_hash(path)


def verify_model(weights):
    path = MODEL_ROOT / weights["category"] / weights["file"]
    if not path.is_file():
        raise FileNotFoundError(f"ACE-Step не встановлено. Запустіть Install-StudioModels.ps1 -Family ace-step")
    stat = path.stat()
    if stat.st_size != weights["bytes"] or model_digest(path, stat.st_size, stat.st_mtime_ns) != weights["sha256"]:
        raise ValueError(f"Файл ACE-Step не відповідає SHA-256 або розміру у реєстрі: {path}")


def write_ticket(path, ticket):
    temporary = path.with_suffix(".tmp")
    write_json(temporary, ticket)
    temporary.replace(path)


def job_id(client, graph, path):
    client.status()
    queue = client.queue()
    saved = read_json(path) if path.is_file() else {}
    previous = saved.get("prompt_id")
    if previous and saved["state"] != "rejected":
        if any(item[1] == previous for entries in queue.values() for item in entries):
            return previous
        history = client.history(previous)
        if history and history.get("status", {}).get("status_str") == "success":
            return previous
        if not history:
            if saved["state"] == "submitting":
                raise ComfyError(f"ComfyUI не підтвердив завдання {previous}. Перевірте історію перед повторним поданням")
            if saved.get("state") == "accepted":
                raise ComfyError(f"ComfyUI втратив історію завдання {previous}. Використайте інший кеш після перевірки черги")
    identifier = str(uuid4())
    write_ticket(path, {"state": "submitting", "prompt_id": identifier})
    graph = set_inputs(graph, {("106", "filename_prefix"): f"studio/music/{identifier}"})
    try:
        accepted = client.submit(graph, prompt_id=identifier)
    except ComfyError as exc:
        if isinstance(exc.__cause__, HTTPError) and exc.__cause__.code == 400:
            write_ticket(path, {"state": "rejected", "prompt_id": identifier})
        raise ComfyError(f"ACE-Step, завдання {identifier}. {exc}") from exc
    write_ticket(path, {"state": "accepted", "prompt_id": accepted})
    return accepted


def cached_result(folder):
    record = folder / "result.json"
    if not record.is_file():
        return None
    result = read_json(record)
    for name in ("original", "wav"):
        path = folder / result[name]
        if not path.is_file() or file_hash(path) != result["sha256"][name]:
            return None
    if "full_scale_windows" not in result["quality"]:
        result["quality"] = inspect_audio(folder / result["wav"])
        write_ticket(record, result)
    return result


def collect(client, graph, folder, values, weights, graph_hash):
    verify_model(weights)
    identifier = job_id(client, graph, folder / "job.json")
    history = client.wait(identifier, timeout=TIMEOUT, interval=1)
    with tempfile.TemporaryDirectory(dir=folder, prefix=".audio-") as temp:
        scratch = Path(temp)
        downloads = client.download(history, scratch / "download")
        if len(downloads) != 1 or downloads[0].suffix.lower() != ".flac":
            raise ComfyError(f"ACE-Step, завдання {identifier}. Потрібен один FLAC")
        wav = scratch / "music.wav"
        make_wav(downloads[0], wav)
        quality = inspect_audio(wav)
        if abs(quality["duration_ms"] - values["duration"] * 1000) > 100:
            raise ValueError(f"ACE-Step, завдання {identifier}. Несподівана тривалість WAV")
        result = {"prompt_id": identifier, "parameters": values, "model": weights, "graph_sha256": graph_hash,
                  "quality": quality, "original": "original.flac", "wav": wav.name,
                  "sha256": {"original": file_hash(downloads[0]), "wav": file_hash(wav)}}
        events = {name: data.get("timestamp") for name, data in history["status"]["messages"]}
        start, finish = events.get("execution_start"), events.get("execution_success")
        if start and finish:
            result["generation_seconds"] = round((finish - start) / 1000, 3)
        downloads[0].replace(folder / result["original"])
        wav.replace(folder / result["wav"])
        write_ticket(folder / "result.json", result)
    return result


def synthesize(request, cache, *, client=None, worker=None):
    engine = engine_for(request)
    if engine == STABLE:
        from .stable import synthesize_stable
        return synthesize_stable(stable_parameters(request), cache, worker)
    values = parameters({name: value for name, value in request.items() if name != "engine"})
    graph = graph_for(values)
    graph_hash = file_hash(GRAPH)
    weights = model_record()
    folder = Path(cache).resolve() / key([graph_hash, weights["sha256"], graph])
    with file_lock(folder / ".lock", TIMEOUT + 60):
        result = cached_result(folder)
        hit = result is not None
        if not hit:
            result = collect(client or ComfyClient(), graph, folder, values, weights, graph_hash)
    return {**result, "original": str(folder / result["original"]), "wav": str(folder / result["wav"]),
            "cached": hit, "engine": ACE}
