"""Вибір рушія і перевірка ефективних параметрів музики."""

import math
from pathlib import Path
import re

from ..runtime import ROOT, file_hash, read_json
from . import profile as ace


ACE = "ace_step"
STABLE = "stable_audio_3"
DEFAULT_ENGINE = STABLE
STABLE_PROFILE = ROOT / "production/music/stable_audio_3/profile.json"
LICENSE = "Stable Audio Community License і Gemma Terms of Use"
ACE_FIELDS = frozenset({"instrumental", "bpm", "key_scale", "time_signature", "lyrics"})


def engine_for(request):
    legacy = request.get("model") == ace.MODEL or not ACE_FIELDS.isdisjoint(request)
    engine = request.get("engine", ACE if legacy else DEFAULT_ENGINE)
    if engine not in (ACE, STABLE):
        raise ValueError(f"Невідомий музичний рушій {engine!r}. Доступні {ACE} і {STABLE}.")
    return engine


def duration_limit(engine):
    return ace.MAX_SECONDS if engine == ACE else read_json(STABLE_PROFILE)["max_seconds"]


def stable_parameters(request):
    defaults = {"duration": 30.0, "model": "medium", "seed": 0,
                "inference_steps": 8, "chunked_decode": True, "method": "text_to_audio"}
    optional = {"engine", "prompt", "reference", "reference_sha256", "rights_confirmed",
                "init_noise_level", "mask_start_seconds", "mask_end_seconds"}
    unknown = request.keys() - defaults.keys() - optional
    if unknown:
        raise ValueError(f"Medium не підтримує параметри {', '.join(sorted(unknown))}. "
                         "Темп, тональність та інструменти задавайте в prompt.")
    values = {**defaults, **request, "engine": STABLE}
    prompt = values.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Medium потребує непорожнього prompt.")
    values["prompt"] = prompt.strip()
    duration = values["duration"]
    maximum = duration_limit(STABLE)
    if type(duration) not in (int, float) or not math.isfinite(duration) or not 5 <= duration <= maximum:
        raise ValueError(f"Підтверджений профіль Medium підтримує від 5 до {maximum} с.")
    values["duration"] = round(duration * 44100) / 44100
    if values["model"] != "medium" or type(values["inference_steps"]) is not int or values["inference_steps"] != 8:
        raise ValueError("Підтверджений профіль Stable Audio 3 використовує модель medium із 8 кроками.")
    if type(values["seed"]) is not int or not 0 <= values["seed"] <= ace.SEED_MAX:
        raise ValueError(f"seed має бути цілим числом від 0 до {ace.SEED_MAX}.")
    if values["chunked_decode"] is not True:
        raise ValueError("Робочий профіль Medium потребує chunked_decode=true.")
    method = values["method"]
    if method not in ("text_to_audio", "audio_to_audio", "continuation", "inpainting"):
        raise ValueError(f"Режим Medium {method!r} не підтримується.")
    if method == "text_to_audio":
        if optional.intersection(request) - {"engine", "prompt"}:
            raise ValueError("Параметри референсу та маски доступні тільки для редагування.")
        return values

    source = values.get("reference")
    expected = values.get("reference_sha256")
    if values.get("rights_confirmed") is not True:
        raise ValueError("Для редагування потрібно підтвердити права на аудіоджерело.")
    if not isinstance(source, (str, Path)) or not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError("Для редагування потрібні reference і reference_sha256.")
    path = Path(source).resolve(strict=True)
    if not path.is_file() or file_hash(path) != expected:
        raise ValueError("Файл референсу не відповідає вказаному SHA-256.")
    values["reference"] = str(path)
    if method == "audio_to_audio":
        noise = values.setdefault("init_noise_level", .65)
        if type(noise) not in (int, float) or not 0 < noise <= 1 or {"mask_start_seconds", "mask_end_seconds"} & request.keys():
            raise ValueError("Audio-to-Audio приймає 0 < init_noise_level <= 1.")
    elif method == "inpainting":
        begin, end = values.get("mask_start_seconds"), values.get("mask_end_seconds")
        if (type(begin) not in (int, float) or type(end) not in (int, float)
                or not 0 <= begin < end <= values["duration"] or "init_noise_level" in request):
            raise ValueError("Inpainting потребує впорядкованих меж маски в композиції.")
    elif {"init_noise_level", "mask_start_seconds", "mask_end_seconds"} & request.keys():
        raise ValueError("Continuation обчислює початок маски за кінцем референсу.")
    return values


def parameters(request):
    if engine_for(request) == ACE:
        return ace.parameters({key: value for key, value in request.items() if key != "engine"})
    return stable_parameters(request)
