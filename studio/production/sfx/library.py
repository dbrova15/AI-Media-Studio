"""Записи бібліотеки SFX, права джерел і незмінні артефакти."""

from datetime import datetime, timezone
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from ..runtime import ROOT, file_hash, file_lock, read_json, write_json
from .audio_backend import audio_operation


CATEGORIES = ("combat", "magic", "creatures", "environment", "foley", "interface",
              "card_game", "cinematic", "ambience")
STATUSES = ("draft", "approved", "archived")
HEX_ID = re.compile(r"[0-9a-f]{32}")
SHA256 = re.compile(r"[0-9a-f]{64}")
MASTER = "Master.wav"
CARD = "asset.json"
ANALYSIS = "Analysis.json"


def library_root():
    override = os.getenv("STUDIO_SFX_LIBRARY")
    if override:
        return Path(override).resolve()
    storage = (ROOT / "studio/storage-root.txt").read_text(encoding="utf-8-sig").strip()
    return (Path(storage) / "sfx_library").resolve()


def metadata(request):
    result = {}
    for name in ("name", "description", "project", "category"):
        value = request.get(name, "")
        if not isinstance(value, str) or (name in ("name", "project", "category") and not value.strip()):
            raise ValueError(f"{name} має бути текстом. Назва, проєкт і категорія обов’язкові.")
        result[name] = value.strip()
    if result["category"] not in CATEGORIES:
        raise ValueError(f"Невідома категорія SFX: {result['category']!r}")
    tags = request.get("tags", [])
    if not isinstance(tags, list) or any(not isinstance(tag, str) or not tag.strip() for tag in tags):
        raise ValueError("tags має бути списком непорожніх рядків.")
    result["tags"] = list(dict.fromkeys(tag.strip() for tag in tags))
    return result


def verified_source(request):
    license_name, origin = request.get("license"), request.get("origin")
    if request.get("rights_confirmed") is not True or any(
            not isinstance(value, str) or not value.strip() for value in (license_name, origin)):
        raise ValueError("Для зовнішнього аудіо потрібні rights_confirmed, license і origin.")
    expected = request.get("sha256")
    if not isinstance(expected, str) or not SHA256.fullmatch(expected):
        raise ValueError("Вкажіть SHA-256 зовнішнього аудіо.")
    path = Path(request["file"]).resolve(strict=True)
    if not path.is_file() or file_hash(path) != expected:
        raise ValueError(f"SHA-256 не збігається: {path}")
    return path, expected


class Library:
    def __init__(self, root=None):
        self.root = Path(root).resolve() if root is not None else library_root()

    def folder(self, asset_id):
        if not isinstance(asset_id, str) or not HEX_ID.fullmatch(asset_id):
            raise ValueError(f"Некоректний ID звуку: {asset_id!r}")
        path = self.root / asset_id
        if path.resolve() != path:
            raise ValueError(f"Тека ID перебуває поза очікуваним шляхом: {asset_id}")
        return path

    def get(self, asset_id):
        folder = self.folder(asset_id)
        path = folder / CARD
        if path.resolve() != path:
            raise ValueError(f"Некоректний шлях метаданих: {asset_id}")
        record = read_json(path)
        if record["id"] != asset_id or record["schema_version"] != 1 or record["status"] not in STATUSES:
            raise ValueError(f"Некоректна картка SFX: {asset_id}")
        return record

    def artifact(self, record, kind):
        folder = self.folder(record["id"])
        path = (folder / record[kind]).resolve(strict=True)
        if path.parent != folder or not path.is_file() or file_hash(path) != record["sha256"][kind]:
            raise ValueError(f"Артефакт {kind} має неправильний шлях або SHA-256: {record['id']}")
        return path

    def records(self, *, project=None, category=None, status=None):
        for folder in sorted(self.root.glob("*")):
            if not HEX_ID.fullmatch(folder.name):
                continue
            record = self.get(folder.name)
            if ((project is None or record["project"] == project)
                    and (category is None or record["category"] == category)
                    and (status is None or record["status"] == status)):
                yield record

    def inspect(self, asset_id):
        record = self.get(asset_id)
        group = record["group_id"]
        variants = (item for item in self.records(project=record["project"])
                    if group is not None and item["group_id"] == group and item["id"] != asset_id)
        return {**record, "directory": str(self.folder(asset_id)),
                "alternatives": [item["id"] for item in sorted(variants, key=lambda item: item["variant"])]}

    def create(self, fields, raw_name, populate, options, *, output_format="wav", source=None):
        if output_format not in ("wav", "ogg"):
            raise ValueError("output_format має бути wav або ogg.")
        known = metadata(fields)
        started = perf_counter()
        self.root.mkdir(parents=True, exist_ok=True)
        asset_id = uuid4().hex
        with TemporaryDirectory(prefix=".sfx-", dir=self.root) as temporary:
            stage = Path(temporary) / asset_id
            stage.mkdir()
            produced = populate(stage)
            start = datetime.now(timezone.utc).isoformat()
            analysis = audio_operation("process", source or stage / raw_name, stage / MASTER, options)
            files = {"raw": raw_name, "master": MASTER, "analysis": ANALYSIS, "output": MASTER}
            if output_format == "ogg":
                files["output"] = "Preview.ogg"
                analysis["output"] = audio_operation("export", stage / MASTER, stage / files["output"], {})
            write_json(stage / ANALYSIS, analysis)
            record = {**fields, **known, **files, **produced, "id": asset_id, "schema_version": 1,
                      "created_at": start, "status": "draft", "seconds": analysis["master"]["seconds"],
                      "loop": analysis.get("loop"), "output_format": output_format,
                      "sha256": {kind: file_hash(stage / name) for kind, name in files.items()},
                      "wall_seconds": perf_counter() - started}
            write_json(stage / CARD, record)
            stage.rename(self.folder(asset_id))
        return record

    def import_audio(self, request):
        source, expected = verified_source(request)
        suffix = source.suffix.lower()
        raw_name = "Raw" + (suffix if re.fullmatch(r"\.[a-z0-9]{1,10}", suffix) else ".audio")
        fields = {**metadata(request), "prompt": None, "model": None, "revision": None,
                  "parameters": None, "seed": None, "license": request["license"], "origin": request["origin"],
                  "rights_confirmed": True, "group_id": None, "variant": None, "parent_id": None}

        def copy(stage):
            shutil.copyfile(source, stage / raw_name)
            if file_hash(stage / raw_name) != expected or file_hash(source) != expected:
                raise ValueError("Джерело змінилося під час імпорту.")
            return {}

        return self.create(fields, raw_name, copy, request.get("processing", {}),
                           output_format=request.get("output_format", "wav"))

    def derive(self, asset_id, options):
        record = self.get(asset_id)
        raw, source = (self.artifact(record, kind) for kind in ("raw", "master"))
        fields = {name: record[name] for name in (
            "name", "description", "project", "category", "tags", "prompt", "model", "revision", "parameters",
            "seed", "license", "origin", "rights_confirmed")}
        fields.update(parent_id=asset_id, group_id=None, variant=None, analysis_source="parent_master")

        def copy(stage):
            shutil.copyfile(raw, stage / raw.name)
            if file_hash(stage / raw.name) != record["sha256"]["raw"]:
                raise ValueError("Raw змінився перед обробкою.")
            return {}

        return self.create(fields, raw.name, copy, options, source=source)

    def set_status(self, asset_id, status):
        folder = self.folder(asset_id)
        self.get(asset_id)
        with file_lock(folder / ".status.lock", 15):
            record = self.get(asset_id)
            if record["status"] == status:
                return record
            if status not in ("approved", "archived") or record["status"] == "archived":
                raise ValueError(f"Неприпустимий перехід {record['status']} → {status}.")
            if status == "approved":
                for kind in ("raw", "master", "analysis", "output"):
                    self.artifact(record, kind)
            record["status"] = status
            record["status_at"] = datetime.now(timezone.utc).isoformat()
            pending = folder / ".asset.pending"
            write_json(pending, record)
            pending.replace(folder / CARD)
        return record
