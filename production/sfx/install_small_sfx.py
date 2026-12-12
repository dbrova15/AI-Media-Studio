"""Додає перевірений Small SFX до наявного кешу Stable Audio."""

import json
import os
from pathlib import Path

from huggingface_hub import hf_hub_download

from studio.production.runtime import PRODUCTION, file_hash, file_lock, read_json


def repo_cache(hub, manifest):
    return hub / ("models--" + manifest["repo"].replace("/", "--"))


def verify(path, artifact):
    if path.stat().st_size != artifact["bytes"] or file_hash(path) != artifact["sha256"]:
        raise ValueError(f"Розмір або SHA-256 не збігається: {path}")


def install(hub):
    config = PRODUCTION / "sfx"
    manifest = read_json(config / "small-sfx.snapshot.json")
    medium = read_json(PRODUCTION / "music/stable_audio_3/snapshot.json")
    repo = repo_cache(hub, manifest)
    snapshot = repo / "snapshots" / manifest["revision"]
    shared = {row["file"]: row for row in medium["artifacts"]}
    old = repo_cache(hub, medium) / "snapshots" / medium["revision"]
    alias = repo / "refs" / manifest["offline_alias"]
    reused = []
    with file_lock(repo / ".studio-install.lock", 120):
        if alias.is_file() and alias.read_text(encoding="ascii").strip() != manifest["revision"]:
            raise ValueError(f"Кеш Small SFX уже має іншу ревізію: {alias}")
        for artifact in manifest["artifacts"]:
            name = artifact["file"]
            target = snapshot / name
            if not target.is_file():
                print(f"Підготовка {name}", flush=True)
                if artifact == shared.get(name) and (old / name).is_file():
                    source = (old / name).resolve(strict=True)
                    verify(source, artifact)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.link(source, target)
                    reused.append(name)
                else:
                    hf_hub_download(manifest["repo"], name, revision=manifest["revision"], cache_dir=hub)
            verify(target, artifact)
        alias.parent.mkdir(parents=True, exist_ok=True)
        pending = alias.with_suffix(".pending")
        pending.write_text(manifest["revision"], encoding="ascii")
        pending.replace(alias)
    return {"snapshot": str(snapshot), "verified": len(manifest["artifacts"]), "reused": reused}


if __name__ == "__main__":
    from studio.production.stable_audio.runtime import runtime_paths

    print(json.dumps(install(runtime_paths()[1] / "hub"), ensure_ascii=False))
