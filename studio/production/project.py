"""Підготовка сцени, її кеш і рендер монтажного JSON."""

from pathlib import Path
import shutil
import tempfile
import time

from .assemble import assemble
from .audio import mix_tracks
from .music.montage import enabled_tracks, prepare_music, roles_for
from .runtime import PRODUCTION, file_hash, key, probe, read_json, run, tool, write_json
from .timeline import timeline, milliseconds
from .voice import HOME_DIR, speak, subtitles, voices


VIDEO = PRODUCTION / "video"


def stage_layer(layer, base, assets):
    source = (base / layer["source"]).resolve(strict=True)
    if not source.is_file() or layer.get("kind", "image") not in ("image", "video"):
        raise ValueError(f"Некоректне медіаджерело {source}")
    name = file_hash(source) + source.suffix.lower()
    target = assets / name
    if not target.exists():
        shutil.copyfile(source, target)
    return {**layer, "source": name}


def stage_voice(narration, cache):
    voice_id = narration["voice"]
    model = HOME_DIR / "models" / "piper" / voice_id / (voices()[voice_id]["model"] + ".onnx")
    synthesis = {name: value for name, value in narration.items() if name != "delay_ms"}
    signature = key([synthesis, file_hash(model), file_hash(Path(str(model) + ".json")),
                     file_hash(HOME_DIR / "piper_worker.py"), file_hash(HOME_DIR / "piper-tts.lock.txt")])
    output = cache / f"{signature}.wav"
    if not output.is_file() or not output.with_suffix(".json").is_file():
        with tempfile.TemporaryDirectory(dir=cache) as scratch:
            temp = Path(scratch) / "voice.wav"
            speak(synthesis, temp)
            temp.replace(output)
            temp.with_suffix(".json").replace(output.with_suffix(".json"))
    return output, read_json(output.with_suffix(".json"))


def narration_for(scene, duration, cache):
    narration = scene.get("narration")
    if not narration:
        return None, []
    audio, timings = stage_voice(narration, cache)
    delay = narration.get("delay_ms", 0)
    if delay < 0 or delay + timings["duration_ms"] > duration:
        raise ValueError(f"{scene['id']}: озвучення виходить за межі сцени")
    track = {"file": audio, "role": "voice", "start_ms": delay, "duration_ms": timings["duration_ms"]}
    return track, shift_cues(timings["segments"], delay)


def shift_cues(cues, offset):
    return [{**cue, "start_ms": cue["start_ms"] + offset, "end_ms": cue["end_ms"] + offset}
            for cue in cues]


def absolute_tracks(tracks, base, offset=0, duration=None):
    for track in tracks:
        start = track.get("start_ms", 0)
        source = (base / track["file"]).resolve(strict=True)
        placed = {**track, "file": source, "start_ms": offset + start}
        if start < 0:
            raise ValueError(f"Від’ємний час початку аудіо: {source}")
        if duration is not None:
            remaining = duration - start
            length = track.get("duration_ms")
            if length is None:
                available = round(float(probe(source)["format"]["duration"]) * 1000)
                length = min(remaining, available - track.get("source_ms", 0))
            if not 0 < length <= remaining:
                raise ValueError(f"Доріжка виходить за межі сцени: {source}")
            placed["duration_ms"] = length
        yield placed


def prepare_scenes(scenes, spans, base, cache, assets, format_name, width, height, fps, scratch, include_captions, roles=None):
    roles = roles if roles is not None else roles_for({})
    renderer = [VIDEO / "render-scenes.mjs", VIDEO / "package-lock.json", *sorted((VIDEO / "src").glob("*.jsx"))]
    signature = [file_hash(path) for path in renderer]
    jobs, clips, cues, scene_audio, report = [], [], [], [], []
    for scene, span in zip(scenes, spans, strict=True):
        offset = milliseconds(span["start"], fps)
        duration = milliseconds(scene["frames"], fps)
        track, generated = (narration_for(scene, duration, cache) if roles["voice"] or "captions" not in scene
                            else (None, []))
        relative = scene.get("captions", generated)
        if any(not 0 <= cue["start_ms"] < cue["end_ms"] <= duration for cue in relative):
            raise ValueError(f"{scene['id']}: субтитри виходять за межі сцени")
        if track and roles["voice"]:
            scene_audio.append({**track, "start_ms": offset + track["start_ms"]})
        scene_audio.extend(absolute_tracks(enabled_tracks(scene.get("audio", []), roles), base, offset, duration))
        cues.extend(shift_cues(relative, offset))
        render_scene = {name: value for name, value in scene.items()
                        if name not in ("audio", "captions", "transition", "narration", "music_prompt", "music_engine")}
        render_scene = stage_layer(render_scene, base, assets)
        render_scene["layers"] = [stage_layer(layer, base, assets) for layer in scene.get("layers", [])]
        render_scene["captions"] = relative if include_captions else []
        props = {"scene": render_scene, "fps": fps, "width": width, "height": height}
        digest = key([signature, format_name, props])
        clip = cache / f"{digest}.mp4"
        clips.append(clip)
        cached = clip.is_file()
        report.append({**span, "cached": cached, "clip": str(clip)})
        if not cached:
            jobs.append({"inputProps": props, "output": str(scratch / clip.name)})
    return jobs, clips, sorted(cues, key=lambda cue: cue["start_ms"]), scene_audio, report


def render(project_file, destination, cache=None, format_override=None, *, include_captions=True):
    start = time.perf_counter()
    project_file, destination = Path(project_file).resolve(), Path(destination).resolve()
    project = read_json(project_file)
    format_name, width, height, fps, spans = timeline(project, format_override)
    roles = roles_for(project)
    cache = Path(cache).resolve() if cache else project_file.parent / ".render-cache"
    assets = cache / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".render-") as temporary:
        scratch = Path(temporary)
        jobs, clips, cues, scene_audio, report = prepare_scenes(
            project["scenes"], spans, project_file.parent, cache, assets, format_name,
            width, height, fps, scratch, include_captions, roles,
        )
        music, music_report = prepare_music(project, spans, fps, project_file.parent, cache, roles)
        if jobs:
            plan = scratch / "remotion.json"
            write_json(plan, {"format": format_name, "assets": str(assets), "jobs": jobs})
            run([tool("node"), VIDEO / "render-scenes.mjs", plan], cwd=VIDEO)
            for job in jobs:
                rendered = Path(job["output"])
                rendered.replace(cache / rendered.name)
        tracks = absolute_tracks(enabled_tracks(project.get("audio", []), roles), project_file.parent)
        duration = milliseconds(spans[-1]["end"], fps)
        mix_tracks([*tracks, *scene_audio, *music], duration, scratch / "mix.wav")
        assemble(clips, spans, fps, scratch / "mix.wav", scratch / "final.mp4")
        subtitles(scratch / "captions", cues)
        result = {"project": str(project_file), "format": format_name, "fps": fps,
                  "planned_frames": spans[-1]["end"], "timings": cues, "scenes": report,
                  "burned_captions": include_captions,
                  "wall_seconds": round(time.perf_counter() - start, 2),
                  "ffprobe": probe(scratch / "final.mp4")}
        if music_report:
            result["music"] = music_report
        result["ffprobe"]["format"]["filename"] = str(destination / "final.mp4")
        write_json(scratch / "render.json", result)
        destination.mkdir()
        for name in ("mix.wav", "final.mp4", "captions.srt", "captions.vtt", "render.json"):
            (scratch / name).replace(destination / name)
    return result
