"""Локальні ваги, черга GPU та запуск окремого воркера Qwen3-TTS."""

import json
import os
from pathlib import Path
import subprocess

from ..runtime import PRODUCTION, ROOT, file_lock, read_json


WORKER = PRODUCTION / "voice/qwen_worker.py"
PYTHON = PRODUCTION / "voice/.qwen3-tts/Scripts/python.exe"
WEIGHTS = PRODUCTION / "voice/models/qwen3-tts"
RUN_ROOT = ROOT / "runs/qwen3-tts-comparison"
MODEL_SOURCES = PRODUCTION / "voice/qwen3-models.json"
LANGUAGES = ("English", "Chinese", "Japanese", "Korean", "German", "French", "Russian", "Portuguese", "Spanish", "Italian")


def model_info(kind):
    sources = read_json(MODEL_SOURCES) if MODEL_SOURCES.is_file() else {}
    info = sources.get(kind, {})
    directory = WEIGHTS / kind
    installed = bool(info and PYTHON.is_file() and all(
        (directory / item["name"]).is_file() and (directory / item["name"]).stat().st_size == item["size"]
        for item in info["files"]
    ))
    return {"repository": info.get("repository", f"Qwen/Qwen3-TTS-12Hz-1.7B-{kind}"),
            "revision": info.get("revision"), "directory": str(directory), "installed": installed,
            "bytes": sum(item["size"] for item in info.get("files", [])), "languages": list(LANGUAGES)}


def gpu_state():
    def query(fields):
        return subprocess.run(["nvidia-smi", fields, "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, encoding="utf8", errors="replace", timeout=10)

    gpu = query("--query-gpu=name,memory.total,memory.free")
    gpu.check_returncode()
    name, total, free = gpu.stdout.splitlines()[0].rsplit(",", 2)
    apps = query("--query-compute-apps=pid,process_name,used_memory")
    return {"name": name.strip(), "total_mib": int(total), "free_mib": int(free),
            "compute_apps": apps.stdout.splitlines() if apps.returncode == 0 else []}


def invoke(kind, request, timeout):
    model = model_info(kind)
    if not model["installed"]:
        raise FileNotFoundError(f"Модель або ізольоване середовище відсутні: {model['repository']}")
    scratch = RUN_ROOT / "runtime"
    scratch.mkdir(parents=True, exist_ok=True)
    variables = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_DATASETS_OFFLINE": "1",
                 "HF_HUB_DISABLE_TELEMETRY": "1", "GRADIO_ANALYTICS_ENABLED": "false",
                 "TEMP": str(scratch), "TMP": str(scratch), "HF_HOME": str(scratch / "hf"),
                 "NUMBA_CACHE_DIR": str(scratch / "numba"), "CUDA_CACHE_PATH": str(scratch / "cuda")}
    with file_lock(scratch / "gpu.lock", timeout):
        before = gpu_state()
        payload = {**request, "model_dir": model["directory"]}
        try:
            process = subprocess.run([str(PYTHON), "-X", "utf8", "-B", str(WORKER)], input=json.dumps(payload),
                                     capture_output=True, encoding="utf8", errors="replace", timeout=timeout,
                                     env=variables, cwd=ROOT)
        except subprocess.TimeoutExpired:
            raise TimeoutError(f"Перевищено {timeout} с. Процес Qwen3-TTS завершено, GPU: {gpu_state()}") from None
        after = gpu_state()
    try:
        result = json.loads(process.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"Qwen3-TTS завершився з кодом {process.returncode}: {process.stderr[-3600:]}") from None
    if result["status"] != "ok" or process.returncode:
        raise RuntimeError(f"{result.get('type', 'Qwen3-TTS')}: {result.get('error', process.stderr[-2000:])}. "
                           f"VRAM до і після процесу: {before['free_mib']} і {after['free_mib']} МіБ")
    warnings = list(dict.fromkeys(line.strip() for line in process.stderr.splitlines()
                                  if line.strip() and not line.lstrip().startswith("Loading weights")))
    return {**result, "model": model, "gpu_before": before, "gpu_after": after, "warnings": warnings[-20:]}
