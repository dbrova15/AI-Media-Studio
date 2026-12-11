"""Перенесення готового озвучування до окремої монтажної версії."""

from math import ceil
from pathlib import Path
import tempfile

from ..project import absolute_tracks, shift_cues
from ..runtime import probe, read_json, write_json
from ..timeline import milliseconds, timeline


def rebase_media(project, base):
    for track in project.get("audio", []):
        track["file"] = str((base / track["file"]).resolve(strict=True))
    for scene in project["scenes"]:
        for item in [scene, *scene.get("layers", [])]:
            item["source"] = str((base / item["source"]).resolve(strict=True))
        for track in scene.get("audio", []):
            track["file"] = str((base / track["file"]).resolve(strict=True))


def fit(project_file, scene_id, result_file, output, take_id=None, delay_ms=0, tail_ms=0):
    output = output.resolve()
    if output.exists():
        raise FileExistsError(output)
    if min(delay_ms, tail_ms) < 0:
        raise ValueError("Затримка та завершальна пауза мають бути невід’ємними")
    project_file, result_file = project_file.resolve(strict=True), result_file.resolve(strict=True)
    project, result = read_json(project_file), read_json(result_file)
    _, _, _, fps, _ = timeline(project)
    scene_index = next((index for index, item in enumerate(project["scenes"]) if item["id"] == scene_id), None)
    if scene_index is None:
        raise ValueError(f"Немає сцени {scene_id}")
    takes = [take for take in result["takes"] if take_id is None or take["id"] == take_id]
    if len(takes) != 1:
        raise ValueError("Укажіть один результат синтезу через --take")
    take = takes[0]
    soundtrack = (result_file.parent / take["master_path"]).resolve(strict=True)
    duration_ms = round(float(probe(soundtrack)["format"]["duration"]) * 1000)
    rebase_media(project, project_file.parent)
    scene = project["scenes"][scene_index]
    scene.pop("narration", None)
    audio = [track for track in scene.get("audio", []) if track["role"] != "voice"]
    explicit_ends = [track.get("start_ms", 0) + track.get("duration_ms", 1) for track in audio]
    scene["audio"] = [*audio, {"file": str(soundtrack), "role": "voice", "start_ms": delay_ms,
                              "duration_ms": duration_ms}]
    cues = [{k: item[k] for k in ("text", "start_ms", "end_ms")} for item in take["segments"]]
    if any(not 0 <= cue["start_ms"] < cue["end_ms"] <= duration_ms for cue in cues):
        raise ValueError("Таймінги виходять за межі WAV Master")
    scene["captions"] = shift_cues(cues, delay_ms)
    following = project["scenes"][scene_index + 1:scene_index + 2]
    overlap = sum(item.get("transition", {}).get("frames", 0) for item in [scene, *following])
    length = max([delay_ms + duration_ms + tail_ms, *explicit_ends])
    scene["frames"] = max(overlap + 1, ceil(length * fps / 1000))
    timeline(project)
    list(absolute_tracks(scene["audio"], output.parent, duration=milliseconds(scene["frames"], fps)))
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".fit-scene-", dir=output.parent) as scratch:
        stage = Path(scratch) / "project.json"
        write_json(stage, project)
        stage.rename(output)
    return {"output_path": str(output), "scene": scene_id, "frames": scene["frames"], "duration_ms": duration_ms,
            "master_path": str(soundtrack), "model": result.get("model"), "profile": result.get("profile")}
