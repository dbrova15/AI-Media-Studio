"""Запити синтезу, варіації і послідовні пакети Stable Audio."""

from itertools import groupby
import math
from pathlib import Path
from uuid import uuid4

from ..runtime import file_hash, read_json
from .library import SHA256, metadata
from .models import LICENSE, profile_for, worker_for


RAW = "Raw.wav"
METHODS = ("text_to_audio", "audio_to_audio", "inpainting", "continuation")
EDIT_FIELDS = {"reference", "reference_sha256", "rights_confirmed", "reference_origin", "reference_license",
               "init_noise_level", "mask_start_seconds", "mask_end_seconds"}
REQUEST_FIELDS = {"name", "description", "project", "category", "tags", "prompt", "model", "device",
                  "duration", "seed", "seeds", "steps", "variants", "method", "source_id", "processing",
                  "output_format"} | EDIT_FIELDS
MAX_SEED = 2 ** 64 - 1


def number(value, minimum, maximum, name):
    if type(value) not in (int, float) or not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"{name} має бути числом від {minimum} до {maximum}.")
    return value


def edit_parameters(request, base, params):
    method = params["method"]
    if method == "text_to_audio":
        if request.keys() & EDIT_FIELDS:
            raise ValueError("Параметри референсу доступні для Audio Edit.")
        return {}
    expected = request.get("reference_sha256")
    origin, license_name = (request.get(name) for name in ("reference_origin", "reference_license"))
    if (request.get("rights_confirmed") is not True or not isinstance(expected, str)
            or not SHA256.fullmatch(expected) or any(not isinstance(x, str) or not x.strip()
                                                    for x in (origin, license_name))):
        raise ValueError("Audio Edit потребує підтвердження прав, SHA-256, походження й ліцензії референсу.")
    path = (base / request["reference"]).resolve(strict=True)
    if file_hash(path) != expected:
        raise ValueError("SHA-256 референсу не збігається.")
    mask = {"mask_start_seconds", "mask_end_seconds"}
    if method == "audio_to_audio":
        if mask & request.keys():
            raise ValueError("Маску приймає лише inpainting.")
        params["init_noise_level"] = number(request.get("init_noise_level", .65), .000001, 1, "init_noise_level")
    else:
        if "init_noise_level" in request or (method == "continuation" and mask & request.keys()):
            raise ValueError("Для continuation межа маски визначається тривалістю джерела.")
        if method == "inpainting":
            begin = number(request.get("mask_start_seconds"), 0, params["duration"], "mask_start_seconds")
            end = number(request.get("mask_end_seconds"), 0, params["duration"], "mask_end_seconds")
            if begin >= end:
                raise ValueError("Початок маски має передувати кінцю.")
            params.update(mask_start_seconds=begin, mask_end_seconds=end)
    params.update(reference=str(path), reference_sha256=expected)
    return {"path": str(path), "origin": origin, "license": license_name, "sha256": expected}


def inherited_request(library, request):
    if "source_id" not in request:
        return request
    source = library.get(request["source_id"])
    values = {name: source[name] for name in ("name", "description", "project", "category", "tags")}
    if source["prompt"]:
        values.update(prompt=source["prompt"], model=source["model"])
    if request.get("method", "text_to_audio") != "text_to_audio":
        values.update(reference=str(library.artifact(source, "master")),
                      reference_sha256=source["sha256"]["master"], rights_confirmed=source["rights_confirmed"],
                      reference_origin=f"sfx:{source['id']}", reference_license=source["license"])
    return {**values, **request}


def seed_values(request):
    explicit = request.get("seeds")
    if explicit is not None:
        if "seed" in request or "variants" in request or not isinstance(explicit, list) or not explicit:
            raise ValueError("seeds має бути непорожнім списком без seed або variants.")
        values = explicit
    else:
        seed, count = request.get("seed", 0), request.get("variants", 1)
        if type(seed) is not int or type(count) is not int or count < 1:
            raise ValueError("seed і variants мають бути цілими числами. variants має бути додатним.")
        if seed < 0 or seed + count - 1 > MAX_SEED:
            raise ValueError(f"Допустимі seed — від 0 до {MAX_SEED}.")
        return range(seed, seed + count)
    if any(type(seed) is not int or not 0 <= seed <= MAX_SEED for seed in values):
        raise ValueError(f"Допустимі seed — від 0 до {MAX_SEED}.")
    if len(set(values)) != len(values):
        raise ValueError("Кожен варіант потребує відмінного seed.")
    return values


def prepare(library, request, base, *, group_id=None):
    if not isinstance(request, dict) or request.keys() - REQUEST_FIELDS:
        raise ValueError("Невідомі параметри запиту генерації SFX.")
    request = inherited_request(library, request)
    fields = metadata(request)
    profile = profile_for(request.get("model", "small-sfx"), request.get("device"))
    prompt, method = request.get("prompt"), request.get("method", "text_to_audio")
    if not isinstance(prompt, str) or not prompt.strip() or method not in METHODS:
        raise ValueError("Вкажіть непорожній prompt і підтримуваний method.")
    duration = number(request.get("duration", 5), 5, profile["max_seconds"], "duration")
    steps = request.get("steps", 8)
    if type(steps) is not int or steps < 1:
        raise ValueError("steps має бути додатним цілим числом.")
    params = {"prompt": prompt.strip(), "method": method, "duration": duration, "steps": steps}
    reference = edit_parameters(request, base, params)
    processing = request.get("processing", {})
    if not isinstance(processing, dict):
        raise ValueError("processing має бути об’єктом JSON.")
    processing = {"trim_silence": fields["category"] != "ambience", "target_peak_db": -2, **processing}
    output_format = request.get("output_format", "wav")
    if output_format not in ("wav", "ogg"):
        raise ValueError("output_format має бути wav або ogg.")
    fields.update(prompt=params["prompt"], model=profile["model"], revision=profile["revision"],
                  device=profile["device"], license=LICENSE, origin=profile["repo"],
                  rights_confirmed=True, parent_id=request.get("source_id"), reference=reference or None,
                  weights_sha256=profile["weights_sha256"], group_id=group_id or uuid4().hex)
    return [{**fields, "seed": seed, "variant": index, "parameters": {**params, "seed": seed},
             "processing": processing, "output_format": output_format}
            for index, seed in enumerate(seed_values(request), 1)]


def create_asset(library, item, worker, *, attempt=None):
    if attempt is None:
        attempt = library.root / ".attempts" / uuid4().hex
    attempt.mkdir(parents=True, exist_ok=True)
    def populate(stage):
        result = worker.execute(item["parameters"], stage, attempt)
        resources = read_json(attempt / "resources.json") if (attempt / "resources.json").is_file() else {}
        return {"telemetry": result, "resources": resources.get("peaks", {}),
                "resource_errors": resources.get("errors", []), "attempt": str(attempt)}

    fields = {name: value for name, value in item.items() if name not in ("processing", "output_format")}
    return library.create(fields, RAW, populate, item["processing"], output_format=item["output_format"])


def run_batch(library, items):
    completed, errors = [], []
    for (model, device), jobs in groupby(items, key=lambda job: (job["model"], job["device"])):
        with worker_for(model, device) as worker:
            for job in jobs:
                try:
                    completed.append(create_asset(library, job, worker))
                except (OSError, ValueError, RuntimeError) as error:
                    errors.append({"name": job["name"], "seed": job["seed"], "model": model, "device": device,
                                   "message": str(error), "remaining_in_group": sum(1 for _ in jobs)})
                    break
    return {"status": "error" if errors else "ok", "assets": completed, "errors": errors}
