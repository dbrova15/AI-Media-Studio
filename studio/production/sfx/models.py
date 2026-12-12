"""Локальні моделі SFX і профілі пристроїв."""

from ..runtime import PRODUCTION, read_json
from ..stable_audio.runtime import StableWorker, python_path, runtime_paths
from ..music.engines import STABLE_PROFILE


MODELS = {"medium": ("cuda",), "small-sfx": ("cpu", "cuda")}
LICENSE = "Stable Audio Community License і Gemma Terms of Use"
SMALL_SNAPSHOT = PRODUCTION / "sfx/small-sfx.snapshot.json"


def profile_for(model, device=None):
    if model not in MODELS:
        raise ValueError(f"Невідома модель SFX: {model!r}")
    device = MODELS[model][0] if device is None else device
    if device not in MODELS[model]:
        raise ValueError(f"{model} підтримує пристрої {', '.join(MODELS[model])}.")
    profile = read_json(STABLE_PROFILE)
    if model == "small-sfx":
        manifest = read_json(SMALL_SNAPSHOT)
        profile.update(model=model, repo=manifest["repo"], revision=manifest["revision"],
                       weights_sha256=manifest["artifacts"][0]["sha256"],
                       min_free_ram_mib=8192, min_free_vram_mib=5120,
                       timeout_seconds=900 if device == "cpu" else 360)
    return {**profile, "device": device}


def snapshot_for(profile):
    path = SMALL_SNAPSHOT if profile["model"] == "small-sfx" else STABLE_PROFILE.with_name("snapshot.json")
    manifest = read_json(path)
    hub = runtime_paths()[1] / "hub"
    repo = hub / ("models--" + profile["repo"].replace("/", "--"))
    return repo / "snapshots" / profile["revision"], repo / "refs" / manifest["offline_alias"], manifest


def worker_for(model, device):
    profile = profile_for(model, device)
    return StableWorker(profile, ["-m", "studio.production.sfx.worker", model, device])


def status():
    runtime, cache = runtime_paths()
    models = {}
    for name, devices in MODELS.items():
        profile = profile_for(name)
        snapshot, alias, manifest = snapshot_for(profile)
        installed = (python_path(runtime).is_file() and alias.is_file()
                     and alias.read_text(encoding="ascii").strip() == profile["revision"]
                     and all((snapshot / row["file"]).is_file() for row in manifest["artifacts"]))
        models[name] = {**profile, "devices": list(devices), "installed_files_present": installed}
    return {"models": models, "runtime": str(runtime), "cache": str(cache)}
