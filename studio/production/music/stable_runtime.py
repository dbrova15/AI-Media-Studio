"""Профіль Music Studio для спільного офлайн-воркера Stable Audio."""

from ..runtime import read_json
from ..stable_audio import runtime
from ..stable_audio.runtime import python_path, runtime_paths
from .engines import ACE, DEFAULT_ENGINE, STABLE, STABLE_PROFILE


WORKER = STABLE_PROFILE.with_name("worker.py")


class StableWorker(runtime.StableWorker):
    def __init__(self):
        super().__init__(read_json(STABLE_PROFILE), [str(WORKER)])


def engine_status():
    root, cache = runtime_paths()
    profile = read_json(STABLE_PROFILE)
    repo = cache / "hub/models--stabilityai--stable-audio-3-medium"
    ref = repo / "refs/main"
    manifest = read_json(STABLE_PROFILE.with_name("snapshot.json"))
    snapshot = repo / "snapshots" / profile["revision"]
    installed = python_path(root).is_file() and ref.is_file()
    installed = installed and ref.read_text(encoding="ascii").strip() == profile["revision"]
    installed = installed and all((snapshot / row["file"]).is_file() for row in manifest["artifacts"])
    return {ACE: {"default": DEFAULT_ENGINE == ACE, "source": "ComfyUI"},
            STABLE: {**profile, "default": DEFAULT_ENGINE == STABLE, "installed_files_present": installed,
                     "runtime_path": str(root), "offline_cache": str(cache / "hub")}}
