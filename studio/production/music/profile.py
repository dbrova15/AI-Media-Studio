"""Параметри штатного графа ACE-Step 1.5 Turbo AIO."""

import math

from studio.comfy_client import set_inputs
from ..runtime import ROOT, read_json


MODEL = "ace-step-1.5-turbo-aio"
MODEL_FILE = "ace_step_1.5_turbo_aio.safetensors"
GRAPH = ROOT / "workflows/api/text-to-music.json"
MIN_SECONDS = 10
MAX_SECONDS = 120
SEED_MAX = 2**64 - 1
KEYS = {f"{note} {mode}" for mode in ("major", "minor")
        for note in ("C", "C#", "Db", "D", "D#", "Eb", "E", "F", "F#", "Gb", "G", "G#", "Ab", "A", "A#", "Bb", "B")}


def parameters(request):
    defaults = {"duration": 30.0, "instrumental": True, "bpm": 120, "key_scale": "D minor",
                "time_signature": "4", "seed": 0, "inference_steps": 8, "model": MODEL, "lyrics": ""}
    unknown = request.keys() - defaults.keys() - {"prompt"}
    if unknown:
        raise ValueError(f"Непідтримувані параметри музики: {', '.join(sorted(unknown))}")
    values = {**defaults, **request}
    prompt = values.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Для музики потрібен непорожній опис")
    values["prompt"] = prompt.strip()
    duration = values["duration"]
    if type(duration) not in (int, float) or not math.isfinite(duration) or not MIN_SECONDS <= duration <= MAX_SECONDS:
        raise ValueError(f"Тривалість профілю ACE-Step має бути від {MIN_SECONDS} до {MAX_SECONDS} с")
    values["duration"] = float(duration)
    for field, low, high in (("bpm", 10, 300), ("seed", 0, SEED_MAX), ("inference_steps", 1, 10000)):
        value = values[field]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{field} має бути цілим числом від {low} до {high}")
    values["time_signature"] = str(values["time_signature"])
    if values["model"] != MODEL or values["key_scale"] not in KEYS or values["time_signature"] not in ("2", "3", "4", "6"):
        raise ValueError("Непідтримувана модель, тональність або розмір")
    if type(values["instrumental"]) is not bool or not isinstance(values["lyrics"], str):
        raise ValueError("instrumental має бути логічним, а lyrics текстовим значенням")
    if values["instrumental"] and values["lyrics"].strip():
        raise ValueError("Для інструментального режиму залиште поле lyrics порожнім")
    return values


def model_record():
    record = next(model for model in read_json(ROOT / "studio/models.json") if model["file"] == MODEL_FILE)
    return {**record, "id": MODEL, "revision": record["url"].split("/resolve/")[1].split("/")[0]}


def graph_for(values):
    prompt = values["prompt"]
    if values["instrumental"]:
        prompt += "\nInstrumental background score. No vocals, choir or spoken words. Continuous musical flow."
    encoder = {"tags": prompt, "lyrics": "[Instrumental]" if values["instrumental"] else values["lyrics"],
               "bpm": values["bpm"], "keyscale": values["key_scale"], "timesignature": values["time_signature"],
               "seed": values["seed"], "duration": values["duration"]}
    overrides = {("94", field): value for field, value in encoder.items()}
    overrides.update({("98", "seconds"): values["duration"], ("3", "seed"): values["seed"],
                      ("3", "steps"): values["inference_steps"]})
    return set_inputs(read_json(GRAPH), overrides)
