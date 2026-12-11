"""Необхідні метадані, дублі й статуси музичної бібліотеки."""

from contextlib import nullcontext
import os
from pathlib import Path
import re
import shutil
import tempfile
from uuid import uuid4

from ..runtime import ROOT, file_hash, file_lock, read_json, write_json
from .engines import STABLE, engine_for, parameters
from .profile import SEED_MAX
from .quality import inspect_audio, make_wav
from .synthesis import synthesize
from .stable_runtime import StableWorker


DESCRIPTION_FIELDS = ("title", "project", "genre", "description")


def library_root(root=None):
    return Path(root or os.getenv("STUDIO_MUSIC_LIBRARY") or ROOT / "music_library").resolve()


def entry_path(identifier, root):
    if not isinstance(identifier, str) or not re.fullmatch(r"[0-9a-f]{32}", identifier):
        raise ValueError("Потрібен дійсний ID композиції")
    return library_root(root) / identifier


def describe(request):
    description = {}
    for field in DESCRIPTION_FIELDS:
        value = request.get(field, "")
        if not isinstance(value, str) or (field == "title" and not value.strip()):
            raise ValueError(f"Потрібне текстове поле {field}")
        description[field] = value.strip()
    return description


def generated_takes(request, cache, worker=None):
    count = request.get("alternatives", 1)
    if type(count) is not int or not 1 <= count <= 16:
        raise ValueError("Потрібно від 1 до 16 альтернатив")
    values = parameters({k: v for k, v in request.items() if k not in (*DESCRIPTION_FIELDS, "alternatives")})
    start = values["seed"]
    stable = engine_for(values) == STABLE
    manager = StableWorker() if stable and worker is None else nullcontext(worker)
    with manager as active_worker:
        for offset in range(count):
            result = synthesize({**values, "seed": (start + offset) % (SEED_MAX + 1)}, cache, worker=active_worker)
            if not stable:
                result.update(source="Локальний ComfyUI", license="Ліцензію композиції не задано")
            yield result


def publish(root, description, takes):
    root.mkdir(parents=True, exist_ok=True)
    identifier = uuid4().hex
    final = root / identifier
    with tempfile.TemporaryDirectory(dir=root, prefix=".entry-") as temporary:
        stage = Path(temporary) / "entry"
        stage.mkdir()
        records = []
        for take in takes:
            take_id = uuid4().hex
            directory = stage / take_id
            directory.mkdir()
            record = {**take, "id": take_id}
            for kind in ("original", "wav", "analysis"):
                if kind not in record:
                    continue
                source = Path(record[kind])
                target = directory / (source.name if record.get("engine") == STABLE else f"{kind}{source.suffix.lower()}")
                shutil.copyfile(source, target)
                if file_hash(target) != record["sha256"][kind]:
                    raise ValueError(f"Змінився файл дубля {source}")
                record[kind] = target.relative_to(stage).as_posix()
            records.append(record)
        manifest = {**description, "id": identifier, "status": "draft", "takes": records}
        write_json(stage / "manifest.json", manifest)
        stage.rename(final)
    return manifest


def generate(request, *, root=None, worker=None):
    root = library_root(root)
    description = describe(request)
    takes = generated_takes(request, root / ".synthesis-cache", worker=worker)
    return publish(root, description, takes)


def import_audio(source, request, *, root=None):
    source = Path(source).resolve(strict=True)
    if source.suffix.lower() not in {".wav", ".flac", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".aiff", ".aif"}:
        raise ValueError("Потрібен підтримуваний музичний аудіофайл")
    description = describe(request)
    for field in ("source", "license"):
        if not isinstance(request.get(field), str) or not request[field].strip():
            raise ValueError(f"Імпорт потребує текстового поля {field}")
    if request.get("rights_confirmed") is not True:
        raise ValueError("Для імпорту потрібно підтвердити права на композицію")
    root = library_root(root)
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix=".import-") as temporary:
        original = Path(temporary) / f"original{source.suffix.lower()}"
        shutil.copyfile(source, original)
        wav = Path(temporary) / "music.wav"
        make_wav(original, wav)
        take = {"engine": "import", "source": request["source"], "license": request["license"], "rights_confirmed": True,
                "original": str(original), "wav": str(wav), "quality": inspect_audio(wav),
                "sha256": {"original": file_hash(original), "wav": file_hash(wav)}}
        return publish(root, description, [take])


def inspect(identifier, *, root=None):
    return read_json(entry_path(identifier, root) / "manifest.json")


def list_tracks(*, root=None, project=None):
    for path in sorted(library_root(root).glob("*/manifest.json")):
        manifest = read_json(path)
        if project is None or manifest["project"] == project:
            yield {key: manifest[key] for key in ("id", "title", "project", "genre", "status")}


def change_status(identifier, status, *, take_id=None, root=None):
    folder = entry_path(identifier, root)
    # Перевірка існування до створення файла блокування.
    if not (folder / "manifest.json").is_file():
        raise FileNotFoundError(f"Композицію не знайдено: {identifier}")
    with file_lock(folder / ".lock", 30):
        record = inspect(identifier, root=root)
        if status == "approved" and record["status"] == "draft":
            if not any(take["id"] == take_id for take in record["takes"]):
                raise ValueError("Зазначте наявний дубль для затвердження")
            record["approved_take"] = take_id
        elif status != "archived" and not (record["status"] == status and record.get("approved_take") == take_id):
            raise ValueError("Затверджений дубль зберігається. Для заміни створіть нову композицію")
        record["status"] = status
        temporary = folder / ".manifest.tmp"
        write_json(temporary, record)
        temporary.replace(folder / "manifest.json")
    return record


def approved_wav(identifier, take_id=None, *, root=None):
    record = inspect(identifier, root=root)
    approved = record.get("approved_take")
    if record["status"] != "approved" or (take_id is not None and take_id != approved):
        raise ValueError(f"Потрібен затверджений дубль композиції {identifier}")
    take = next(item for item in record["takes"] if item["id"] == approved)
    wav = entry_path(identifier, root) / take["wav"]
    if file_hash(wav) != take["sha256"]["wav"]:
        raise ValueError(f"Змінено затверджений WAV {identifier}/{approved}")
    return wav
