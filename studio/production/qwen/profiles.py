"""Версійна бібліотека локальних голосових референсів."""

from datetime import datetime, timezone
from hashlib import file_digest
from pathlib import Path
import re
import shutil
import tempfile

from ..runtime import ROOT, probe, read_json, write_json
from .runtime import file_lock


LIBRARY = ROOT / "voice_library"
LIFECYCLE = {"draft": {"approved", "archived"}, "approved": {"archived"}, "archived": set()}


def digest(path):
    with Path(path).open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def slug(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", value):
        raise ValueError("ID має містити малі ASCII-літери, цифри, дефіс або нижнє підкреслення")
    return value


def location(profile):
    if not isinstance(profile, dict) or profile.keys() != {"project", "slug", "version", "name"}:
        raise ValueError("Профіль потребує project, slug, version і name")
    version = profile["version"]
    if type(version) is not int or version < 1 or not isinstance(profile["name"], str) or not profile["name"].strip():
        raise ValueError("Профіль потребує додатної версії й непорожньої назви")
    project, voice = slug(profile["project"]), slug(profile["slug"])
    return f"{project}_{voice}_v{version}", LIBRARY / project / voice / f"v{version}"


def iter_profiles():
    for config in sorted(LIBRARY.glob("*/*/v*/profile.json")):
        yield config, read_json(config)


def lookup(voice_id, *, verify=True):
    if not isinstance(voice_id, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*_v[1-9][0-9]*", voice_id):
        raise ValueError("Потрібен ID версійного голосового профілю")
    matches = [(path, data) for path, data in iter_profiles() if data.get("id") == voice_id]
    if len(matches) != 1:
        raise ValueError(f"Профіль відсутній або ID неоднозначний: {voice_id}")
    path, record = matches[0]
    if verify:
        for file in ("reference.wav", "reference.txt"):
            if digest(path.parent / file) != record["sha256"][file]:
                raise ValueError(f"Змінено референс профілю {voice_id}: {file}")
    return path.parent, record


def register(profile, reference, transcript, language, model, rights, *, design=None):
    voice_id, target = location(profile)
    if target.exists() or any(data.get("id") == voice_id for _, data in iter_profiles()):
        raise FileExistsError(f"Виберіть нову версію профілю {voice_id}")
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("Потрібна точна транскрипція референсу")
    if not isinstance(rights, str) or not rights.strip():
        raise ValueError("Потрібен опис прав на референс")
    reference = Path(reference).resolve(strict=True)
    audio = probe(reference)
    if reference.suffix.lower() != ".wav" or not any(s["codec_type"] == "audio" for s in audio["streams"]):
        raise ValueError("Референс має бути локальним WAV")
    if float(audio["format"]["duration"]) <= 0:
        raise ValueError("Референс WAV має бути непорожнім")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".register-") as temp:
        stage = Path(temp) / "profile"
        stage.mkdir()
        shutil.copyfile(reference, stage / "reference.wav")
        (stage / "reference.txt").write_text(transcript.strip() + "\n", encoding="utf8")
        (stage / "LICENSE.md").write_text(f"# Права голосового профілю\n\n{rights.strip()}\n", encoding="utf8")
        if design:
            (stage / "design_prompt.txt").write_text(design["instruct"] + "\n", encoding="utf8")
        files = {item.name: digest(item) for item in stage.iterdir()}
        record = {**profile, "id": voice_id, "language": language, "status": "draft",
                  "source": "voice_design" if design else "authorized_recording", "model": model,
                  "designed_with": design, "rights": rights,
                  "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "reference_audio": "reference.wav", "reference_text": "reference.txt",
                  "reference_duration_ms": round(float(audio["format"]["duration"]) * 1000), "sha256": files}
        write_json(stage / "profile.json", record)
        with file_lock(LIBRARY / ".register.lock", 10):
            if target.exists() or any(data.get("id") == voice_id for _, data in iter_profiles()):
                raise FileExistsError(f"Виберіть нову версію профілю {voice_id}")
            stage.rename(target)
    return target, record


def set_status(voice_id, status):
    directory, _ = lookup(voice_id, verify=False)
    with file_lock(directory / ".status.lock", 10):
        _, record = lookup(voice_id)
        if status not in LIFECYCLE[record["status"]]:
            raise ValueError(f"Заборонений перехід {record['status']} → {status}")
        record["status"] = status
        record["status_updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with tempfile.TemporaryDirectory(dir=directory, prefix=".state-") as temp:
            current = Path(temp) / "profile.json"
            write_json(current, record)
            current.replace(directory / "profile.json")
    return directory, record
