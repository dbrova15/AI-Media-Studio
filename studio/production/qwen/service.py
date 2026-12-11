"""Програмний інтерфейс Voice Studio для Qwen3-TTS."""

from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4

from ..runtime import ROOT, read_json, write_json
from ..voice import subtitles
from . import audio, profiles, runtime, text


CACHE = ROOT / "runs/.qwen3-tts-cache"
COMMON = {"engine", "mode", "language", "output_dir", "output_format", "text", "items", "generation",
          "seed", "batch_size", "timeout_s", "max_chars", "pause_ms", "pronunciation_dictionary",
          "postprocess", "use_cache", "attention"}
GENERATION = {"do_sample", "top_k", "top_p", "temperature", "repetition_penalty", "max_new_tokens",
              "subtalker_dosample", "subtalker_top_k", "subtalker_top_p", "subtalker_temperature"}


def success(**data):
    return {"status": "ok", "job_id": uuid4().hex, "warnings": [], "errors": [], **data}


def bounded(request, key, defaults, low, high):
    value = request.get(key, defaults)
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{key} має бути цілим числом від {low} до {high}")
    return value


def language_for(request):
    language = request.get("language", "English")
    if language not in runtime.LANGUAGES:
        raise ValueError(f"Мова Qwen3-TTS не підтримується: {language}")
    return language


def generation_for(request):
    values = request.get("generation", {})
    if not isinstance(values, dict) or values.keys() - GENERATION:
        raise ValueError("Невідомі параметри generation")
    for key, value in values.items():
        kind = key.removeprefix("subtalker_")
        if kind in {"dosample", "do_sample"}:
            valid = type(value) is bool
        elif kind == "top_k":
            valid = type(value) is int and 0 <= value <= 4096
        elif kind == "max_new_tokens":
            valid = type(value) is int and 32 <= value <= 2048
        else:
            valid = type(value) in (int, float) and 0 < value <= (1 if kind == "top_p" else 4)
        if not valid:
            raise ValueError(f"Некоректне generation.{key}")
    return values


def prepare_takes(request, kind, language):
    batch = request.get("items", [{"id": "voice", "text": request.get("text")}])
    if not isinstance(batch, list) or not 1 <= len(batch) <= 64 or "text" in request and "items" in request:
        raise ValueError("Вкажіть один text або від 1 до 64 items")
    pause = bounded(request, "pause_ms", 300, 0, 60000)
    limit = bounded(request, "max_chars", 320, 80, 480)
    takes, seen = [], set()
    for item in batch:
        if not isinstance(item, dict) or item.keys() != {"id", "text"}:
            raise ValueError("Кожна репліка потребує id і text")
        name = profiles.slug(item["id"])
        if name in seen:
            raise ValueError(f"Дублікат репліки: {name}")
        seen.add(name)
        original = item["text"]
        verbatim = kind == "VoiceDesign" and "profile" in request
        if not isinstance(original, str) or len(original) > (480 if verbatim else 24000):
            raise ValueError(f"Некоректна довжина тексту: {name}")
        segments = text.prepare(original, language, request.get("pronunciation_dictionary", {}), pause, limit,
                                verbatim=verbatim)
        takes.append({"id": name, "original_text": original, "segments": segments})
    return takes


def configure(request, kind):
    mode = "voice_design" if kind == "VoiceDesign" else "voice_clone"
    required = {"instruct", "profile"} if kind == "VoiceDesign" else {"voice_id", "evaluation"}
    if request.keys() - COMMON - required:
        raise ValueError("Запит містить параметри, яких ця модель не підтримує")
    if (request.get("engine", "qwen3_tts") != "qwen3_tts" or request.get("mode", mode) != mode
            or request.get("output_format", "wav") != "wav"):
        raise ValueError("Потрібні engine=qwen3_tts, відповідний mode і вихід wav")
    if type(request.get("use_cache", True)) is not bool:
        raise ValueError("use_cache має бути логічним значенням")
    attention = request.get("attention", "sdpa")
    if attention not in ("sdpa", "eager"):
        raise ValueError("Доступні механізми attention: sdpa, eager")
    language = language_for(request)
    job = {"language": language, "attention": attention, "generation": generation_for(request),
           "batch_size": bounded(request, "batch_size", 1, 1, 4)}
    if "seed" in request:
        job["seed"] = bounded(request, "seed", 0, 0, 2**32 - 1)
    reference_hashes, record = None, None
    if kind == "VoiceDesign":
        instruct = request.get("instruct")
        if not isinstance(instruct, str) or not 1 <= len(instruct.strip()) <= 1600:
            raise ValueError("VoiceDesign потребує опису instruct (до 1600 символів)")
        job["instruct"] = instruct
    else:
        directory, record = profiles.lookup(request.get("voice_id"))
        if type(request.get("evaluation", False)) is not bool:
            raise ValueError("evaluation має бути логічним значенням")
        eligible_draft = (request.get("evaluation") and record["status"] == "draft"
                          and record["source"] == "voice_design")
        if not eligible_draft and record["status"] != "approved":
            raise ValueError(f"Профіль {record['id']} потребує статусу approved")
        file = directory / record["reference_audio"]
        job["reference"] = {"path": str(file), "text": (directory / record["reference_text"]).read_text(
            encoding="utf8").strip()}
        reference_hashes = record["sha256"]
    job["takes"] = prepare_takes(request, kind, language)
    return job, record, reference_hashes


def cache_key(job, model, reference_hashes, processing):
    code = [*Path(__file__).parent.glob("*.py"), runtime.WORKER]
    fingerprint = {
        "job": {k: v for k, v in job.items() if k != "reference"},
        "model": [model["repository"], model["revision"]], "reference_hashes": reference_hashes,
        "processing": processing, "code": {file.name: profiles.digest(file) for file in code},
    }
    return sha256(json.dumps(fingerprint, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def execute_takes(stage, kind, job, timeout, processing):
    request = {**job, "takes": [{**take, "output": str(stage / (take["id"] + ".raw.wav"))}
                                for take in job["takes"]]}
    result = runtime.invoke(kind, request, timeout)
    for take, source in zip(result["takes"], request["takes"], strict=True):
        name = take["id"]
        raw, master = stage / f"{name}.raw.wav", stage / f"{name}.wav"
        take["loudness"] = audio.master(raw, master, processing)
        take["raw_path"], take["master_path"] = raw.name, master.name
        take["raw_duration_ms"] = take["duration_ms"]
        take["duration_ms"] = take["loudness"]["master_duration_ms"]
        if processing["trim_start_ms"] or processing["trim_end_ms"]:
            take["raw_segments"] = take["segments"]
            offset = processing["trim_start_ms"]
            cues = [{**cue, "start_ms": max(0, cue["start_ms"] - offset),
                     "end_ms": min(take["duration_ms"], cue["end_ms"] - offset)} for cue in take["segments"]]
            take["segments"] = [cue for cue in cues if cue["start_ms"] < cue["end_ms"]]
        subtitles(stage / name, take["segments"])
        take.update(original_text=source["original_text"], srt=f"{name}.srt", vtt=f"{name}.vtt")
    write_json(stage / "artifact.json", result)
    return result


def generate(request, *, kind="Base", force=False):
    job, record, hashes = configure(request, kind)
    model = runtime.model_info(kind)
    output = Path(request["output_dir"]).resolve()
    if output.exists():
        raise FileExistsError(f"Вкажіть нову вихідну теку: {output}")
    processing = audio.settings(request.get("postprocess", {}))
    timeout = bounded(request, "timeout_s", 900, 15, 7200)
    output.parent.mkdir(parents=True, exist_ok=True)
    cached = request.get("use_cache", True) and not force
    address = CACHE / cache_key(job, model, hashes, processing)
    cache_hit = cached and (address / "artifact.json").is_file()
    with tempfile.TemporaryDirectory(prefix=".qwen-build-", dir=output.parent) as temporary:
        stage = Path(temporary) / "takes"
        if cache_hit:
            shutil.copytree(address, stage)
            result = read_json(stage / "artifact.json")
        else:
            stage.mkdir()
            result = execute_takes(stage, kind, job, timeout, processing)
            if cached:
                publish_cache(address, stage)
        profile = None
        if "profile" in request:
            item = result["takes"][0]
            base = runtime.model_info("Base")
            design = {"instruct": job["instruct"], "seed": job.get("seed"), "generation": job["generation"],
                      "model": model}
            _, profile = profiles.register(request["profile"], stage / item["raw_path"], item["original_text"],
                                           job["language"], base,
                                           "Вигаданий синтетичний голос Qwen3-TTS VoiceDesign. Ваги Apache-2.0.",
                                           design=design)
        response = success(**{k: v for k, v in result.items() if k != "status"}, output_dir=str(output),
                           profile=profile or record, cached=cache_hit,
                           duration_ms=sum(t["duration_ms"] for t in result["takes"]),
                           generation_seconds=0.0 if cache_hit else sum(t["generation_seconds"] for t in result["takes"]))
        write_json(stage / "result.json", response)
        stage.rename(output)
    return response


def publish_cache(address, stage):
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".cache-", dir=CACHE) as directory:
        staging = Path(directory) / "result"
        shutil.copytree(stage, staging)
        try:
            staging.rename(address)
        except FileExistsError:
            if not (address / "artifact.json").is_file():
                raise


def design(request):
    if "profile" in request and ("items" in request or request.get("pronunciation_dictionary")):
        raise ValueError("Для профілю VoiceDesign подайте один точний текст референсу")
    if "profile" in request:
        profiles.location(request["profile"])
    return generate(request, kind="VoiceDesign")


def clone(request, base=ROOT):
    fields = {"profile", "reference_audio", "reference_text", "rights", "rights_confirmed", "language"}
    if request.keys() - fields or request.get("rights_confirmed") is not True:
        raise ValueError("Потрібно явно підтвердити права на синтетичне відтворення: rights_confirmed=true")
    directory, profile = profiles.register(request["profile"], base / request["reference_audio"],
                                           request["reference_text"], language_for(request),
                                           runtime.model_info("Base"), request["rights"])
    return success(output_dir=str(directory), profile=profile, model=profile["model"],
                   duration_ms=profile["reference_duration_ms"])
