"""Профілі на основі встановлених API-графів Wan."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROFILES = json.loads((ROOT / "studio" / "wan_profiles.json").read_text(encoding="utf-8"))


def graph_for(profile, mode, *, prompt=None, seed=None, decoder=None):
    if profile not in PROFILES or mode not in {"image-to-video", "text-to-video"}:
        raise ValueError("Невідомий профіль або режим Wan.")
    settings = PROFILES[profile]
    graph = json.loads((ROOT / "workflows" / "api" / f"{mode}.json").read_text(encoding="utf-8"))
    graph["6"]["inputs"].update(width=settings["width"], height=settings["height"], length=settings["frames"])
    graph["8"]["inputs"]["steps"] = settings["steps"]
    graph["10"]["inputs"]["fps"] = settings["fps"]
    graph["11"]["inputs"]["filename_prefix"] = f"studio/wan-{profile}-{mode}"
    if (decoder or settings["decoder"]) == "spatial-tiles":
        graph["9"]["class_type"] = "VAEDecodeTiled"
        graph["9"]["inputs"].update(tile_size=320, overlap=64, temporal_size=64, temporal_overlap=8)
    if prompt is not None:
        graph["4"]["inputs"]["text"] = prompt
    if seed is not None:
        graph["8"]["inputs"]["seed"] = seed
    return graph
