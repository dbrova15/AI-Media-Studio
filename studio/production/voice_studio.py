"""Диспетчер локального озвучення зі спільним запитом для двигунів."""

import json
import math
import os
from pathlib import Path
import tempfile

from . import voice as legacy
from .qwen import cli as qwen_cli, runtime as qwen_runtime
from .runtime import ROOT, read_json, run, write_json
from .speech_preprocessor import prepare, strip_stress


HOLOS_MODEL = "onnx-int8"
PIPER_SPEAKERS = {"ukrainian": {"lada": 0, "mykyta": 1, "tetiana": 2}}
REQUEST_FIELDS = {"engine", "model", "voice", "language", "speed", "pauses", "seed", "reference_audio",
                  "pronunciation_dictionary", "output_path", "text"}


def holos_paths():
    default = ROOT / "runs/voice-quality-comparison/local"
    directory = Path(os.environ.get("STUDIO_HOLOS_ROOT", default)).resolve()
    return (directory / "holos-onnx/Scripts/python.exe", directory / "holos-model",
            directory / "cc0-voices/names.json")


def list_engines():
    piper = {name: {"language": info["language"], "voices": list(PIPER_SPEAKERS.get(name, {name: None}))}
             for name, info in legacy.voices().items()}
    python, bundle, voices_file = holos_paths()
    installed = (python.is_file() and voices_file.is_file() and
                 all((bundle / path).is_file() for path in
                     ("holos_onnx.json", "encoder.onnx", "prosody.onnx", "decoder.onnx", "voices.npz")))
    holos = [item["id"] for item in read_json(voices_file)["voices"]] if installed else []
    qwen = {kind: qwen_runtime.model_info(kind) for kind in ("VoiceDesign", "Base")}
    return {
        "piper": {"models": piper, "explicit_stress": False, "seed": False, "reference_audio": False},
        "holos": {"models": {HOLOS_MODEL: {"language": "uk", "voices": holos}}, "installed": installed,
                  "explicit_stress": True, "seed": False, "reference_audio": False},
        "qwen3_tts": {"models": qwen, "installed": all(model["installed"] for model in qwen.values()),
                      "explicit_stress": False, "seed": True, "reference_audio": True},
    }


def checked_options(request):
    if not isinstance(request, dict) or request.keys() - REQUEST_FIELDS:
        raise ValueError("Некоректні поля запиту Voice Studio")
    names = ("engine", "model", "voice", "language", "output_path")
    if any(not isinstance(request.get(name), str) or not request[name].strip() for name in names):
        raise ValueError("Потрібні рядки engine, model, voice, language і output_path")
    engine, model, profile, language, _ = (request[name] for name in names)
    catalog = list_engines()
    if engine not in catalog or model not in catalog[engine]["models"]:
        raise ValueError(f"Невідомий двигун або модель: {engine}/{model}")
    options = catalog[engine]
    if not options.get("installed", True):
        raise ValueError(f"{engine}: локальне середовище або ваги відсутні")
    available = options["models"][model]
    if language != available["language"] or profile not in available["voices"]:
        raise ValueError(f"{engine}/{model}: недоступна мова {language} або голос {profile}")
    speed = request.get("speed", 1.0)
    if type(speed) not in (int, float) or not math.isfinite(speed) or not 0.5 <= speed <= 2:
        raise ValueError("speed має бути числом від 0,5 до 2")
    if request.get("seed") is not None and not options["seed"]:
        raise ValueError(f"{engine}/{model} не підтримує керування seed")
    reference = request.get("reference_audio")
    if reference is not None:
        if (not isinstance(reference, dict) or
                any(not isinstance(reference.get(key), str) or not reference[key].strip() for key in ("path", "rights"))):
            raise ValueError("reference_audio потребує path і підтвердження прав rights")
        if not options["reference_audio"]:
            raise ValueError(f"{engine}/{model} не має локального енкодера для reference_audio")
    return speed


def synthesize_piper(request, segments, output, speed):
    voices = PIPER_SPEAKERS.get(request["model"], {})
    config = {"voice": request["model"], "rate": speed, "segments": [
        {"text": strip_stress(item["prepared_text"]), "pause_ms": item["pause_ms"]} for item in segments
    ]}
    if request["voice"] in voices:
        config["speaker_id"] = voices[request["voice"]]
    result = legacy.speak(config, output)
    for cue, item in zip(result["segments"], segments, strict=True):
        cue["text"] = item["text"]
    return result


def synthesize_holos(request, segments, output, speed):
    python, bundle, voices_file = holos_paths()
    voices = {item["id"]: item["name"] for item in read_json(voices_file)["voices"]}
    payload = {"bundle": str(bundle), "voice": voices[request["voice"]], "speed": speed,
               "segments": segments, "output": str(output)}
    reply = run([python, "-X", "utf8", "-B", legacy.HOME_DIR / "holos_worker.py"],
                stdin=json.dumps(payload), capture=True)
    return json.loads(reply)


ENGINES = {"piper": synthesize_piper, "holos": synthesize_holos}


def synthesize_request(request_path):
    request_path = Path(request_path).resolve(strict=True)
    request = read_json(request_path)
    if isinstance(request, dict) and request.get("engine") == "qwen3_tts":
        return qwen_cli.synthesize(request_path)
    speed = checked_options(request)
    dictionary = request.get("pronunciation_dictionary", {})
    if isinstance(dictionary, str):
        dictionary = read_json(request_path.parent / dictionary)
    segments = prepare(request.get("text"), dictionary, request.get("pauses", {}))
    output = (request_path.parent / request["output_path"]).resolve()
    if output.suffix.lower() != ".wav":
        raise ValueError("output_path має вказувати файл WAV")
    metadata = output.with_suffix(".json")
    if output.exists() or metadata.exists():
        raise FileExistsError(f"Вихідний файл уже існує: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".voice-") as scratch:
        staged = Path(scratch) / "voice.wav"
        engine = request["engine"]
        result = ENGINES[engine](request, segments, staged, speed)
        result.update({key: request[key] for key in ("engine", "model", "voice", "language", "text")})
        result["output_path"] = str(output)
        result["speed"] = speed
        staged_metadata = staged.with_suffix(".json")
        write_json(staged_metadata, result)
        staged_metadata.rename(metadata)
        try:
            staged.rename(output)
        except OSError:
            metadata.unlink()
            raise
    return result
