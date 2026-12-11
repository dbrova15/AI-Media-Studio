"""Фіксує незалежні прогони Wan на чинному локальному сервері."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from studio.comfy_client import ComfyClient
from studio.production.wan import graph_for

CASES = (
    ("draft-i2v", "control-low-res", "image-to-video", None, 140),
    ("draft-512-i2v", "draft", "image-to-video", None, 240),
    ("standard-i2v", "standard", "image-to-video", None, 220),
    ("standard-native-t2v", "standard", "text-to-video", None, 240),
    ("standard-tiled-t2v", "standard", "text-to-video", "spatial-tiles", 240),
    ("quality-i2v", "quality", "image-to-video", None, 280),
    ("historic-native", "control-native", "text-to-video", None, 660),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server-pid", type=int, required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    client = ComfyClient()
    args.directory.mkdir(parents=True, exist_ok=True)
    for name, profile, mode, decoder, deadline in CASES:
        if args.cases and name not in args.cases:
            continue
        if any(client.queue().values()):
            raise RuntimeError("Черга зайнята. Новий прогін не поставлено в чергу.")
        graph = graph_for(profile, mode, decoder=decoder)
        if name == "historic-native":
            graph["8"]["inputs"]["seed"] = 898471028164125
            graph["4"]["inputs"]["text"] = ("Cinematic nature footage of green grasses swaying gently in a light breeze "
                "at the edge of a quiet lake. Overcast natural afternoon light, soft green and grey tones, stable camera, "
                "realistic subtle motion. No people or buildings.")
        graph_path = args.directory / f"{name}.json"
        graph_path.write_text(json.dumps(graph, ensure_ascii=False, indent=2), encoding="utf-8")
        with (args.directory / f"{name}.log").open("xb") as log:
            process = subprocess.run([sys.executable, "-X", "utf8", "-B", "-m", "tools.benchmark", str(graph_path),
                                      "--server-pid", str(args.server_pid), "--timeout", str(deadline)],
                                     stdout=log, stderr=subprocess.STDOUT)
        print(f"{name}: {process.returncode}", flush=True)
        if process.returncode and any(client.queue().values()):
            break


if __name__ == "__main__":
    main()
