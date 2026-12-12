"""Пакети WAV/OGG і параметри імпорту в Godot."""

import re
from tempfile import TemporaryDirectory
from pathlib import Path

from ..runtime import file_hash, write_json
from .audio_backend import audio_operation


BASE = re.compile(r"[a-z][a-z0-9_-]{0,79}")
GODOT_GUIDE = """# Імпорт звуків у Godot

Скопіюйте WAV/OGG до нового або наявного проєкту. Маніфест містить категорії, тривалість,
статус і рекомендований тип вузла. Для файлів зі статусом draft спершу прослухайте дублі.

- Для коротких просторових ефектів використовуйте AudioStreamPlayer3D або AudioStreamPlayer2D.
- Для UI та непросторових ефектів використовуйте AudioStreamPlayer.
- Для OGG з увімкненим loop виберіть файл у FileSystem. У вкладці Import увімкніть Loop,
  задайте Loop Offset із маніфесту й натисніть Reimport. У Advanced прослухайте кілька повторів.
- Нумеровані дублі можна додати до AudioStreamRandomizer.
"""


def encode(source, target, options, crossfade):
    if crossfade is None:
        return audio_operation("export", source, target, options)
    with TemporaryDirectory(dir=target.parent) as temporary:
        prepared = Path(temporary) / "loop.wav"
        audio_operation("process", source, prepared, {"loop_ms": crossfade})
        return audio_operation("export", prepared, target, options)


def export_group(library, folder, group, rate):
    ids = group["ids"]
    if (not isinstance(ids, list) or not ids or any(not isinstance(asset_id, str) for asset_id in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("ids має бути непорожнім списком унікальних ID.")
    basename = group["basename"]
    if not isinstance(basename, str) or not BASE.fullmatch(basename):
        raise ValueError("basename має починатися з малої латинської літери й містити лише a-z, цифри, _ або -.")
    assets = []
    for index, asset_id in enumerate(ids, 1):
        record = library.get(asset_id)
        ambience = record["category"] == "ambience"
        spatial = group.get("spatial", record["category"] in ("combat", "creatures", "environment", "foley"))
        loop = group.get("loop", bool(record["loop"]) or ambience)
        if type(spatial) is not bool or type(loop) is not bool:
            raise ValueError("spatial і loop мають бути логічними значеннями.")
        audio_format = group.get("format", "ogg" if ambience or loop else "wav")
        if audio_format not in ("wav", "ogg"):
            raise ValueError("Формат експорту має бути wav або ogg.")
        name = f"{basename}_{index:02d}.{audio_format}" if len(ids) > 1 else f"{basename}.{audio_format}"
        target = folder / name
        if target.exists():
            raise FileExistsError(target)
        source = library.artifact(record, "master")
        crossfade = group.get("crossfade_ms", 250) if loop and not record["loop"] else None
        try:
            result = encode(source, target, {"rate": rate, "channels": 1 if spatial else 2}, crossfade)
        except (OSError, RuntimeError, ValueError) as error:
            raise RuntimeError(f"Експорт {name}: {error}") from error
        if not result["finite"] or result["clipped_samples"]:
            raise ValueError(f"Експорт {name} має недопустимі відліки.")
        assets.append({"id": asset_id, "file": name, "category": record["category"], "seconds": result["seconds"],
                       "status": record["status"], "seed": record["seed"], "model": record["model"],
                       "sample_rate": result["rate"], "channels": result["channels"], "encoding": result["format"],
                       "loop": {"enabled": loop, "offset_seconds": 0}, "sha256": file_hash(target),
                       "playback_node": "AudioStreamPlayer3D" if spatial else "AudioStreamPlayer",
                       "analysis": result})
    return assets


def export_pack(library, request, destination):
    profile = request.get("profile", "godot")
    rate = request.get("sample_rate", 48000)
    groups = request["assets"]
    if profile != "godot" or rate not in (44100, 48000):
        raise ValueError("Профіль godot приймає 44100 або 48000 Гц.")
    if not isinstance(groups, list) or not groups:
        raise ValueError("assets має бути непорожнім списком груп експорту.")
    output = Path(destination).resolve()
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".sfx-export-", dir=output.parent) as temporary:
        stage = Path(temporary) / "pack"
        stage.mkdir()
        assets = [asset for group in groups for asset in export_group(library, stage, group, rate)]
        manifest = {"schema_version": 1, "profile": profile, "assets": assets}
        write_json(stage / "manifest.json", manifest)
        (stage / "README.md").write_text(GODOT_GUIDE, encoding="utf-8")
        stage.rename(output)
    return {**manifest, "directory": str(output)}
