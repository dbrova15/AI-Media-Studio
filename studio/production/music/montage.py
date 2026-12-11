"""Вибір музичного режиму та підготовка доріжок для відеомонтажу."""

import math

from ..runtime import key
from ..timeline import milliseconds
from .engines import duration_limit, engine_for
from .quality import continuous_start
from .synthesis import synthesize
from .timeline import sound_stem


ROLES = ("voice", "music", "ambience", "sfx")
RESERVE_SECONDS = 12
SCENE_MUSIC_GAIN_DB = -12
FALLBACK_FADE_MS = 250
SEED_ATTEMPTS = 3


def roles_for(project):
    roles = project.get("audio_roles", {})
    if not isinstance(roles, dict) or any(name not in ROLES or type(value) is not bool for name, value in roles.items()):
        raise ValueError("audio_roles підтримує логічні перемикачі voice, music, ambience і sfx")
    return {name: roles.get(name, True) for name in ROLES}


def enabled_tracks(tracks, roles):
    return (track for track in tracks if roles.get(track["role"], True))


def scene_take(scene, duration, cache):
    description = scene["music_prompt"]
    if not isinstance(description, str) or not description.strip():
        raise ValueError(f"{scene['id']}: music_prompt має бути непорожнім текстом")
    length = math.ceil(duration / 1000) + RESERVE_SECONDS
    engine = engine_for({"engine": scene["music_engine"]} if "music_engine" in scene else {})
    if length > duration_limit(engine):
        raise ValueError(f"{scene['id']}: для довгої сцени використайте Soundtrack Mode")
    seed = int(key([scene["id"], description.strip()])[:15], 16)
    prompts = []
    for offset in range(SEED_ATTEMPTS):
        try:
            result = synthesize({"prompt": description, "duration": length, "seed": seed + offset, "engine": engine}, cache)
        except (OSError, RuntimeError, ValueError) as exc:
            raise RuntimeError(f"{scene['id']}: {exc}") from exc
        prompts.append(result["prompt_id"])
        start = continuous_start(result["quality"], duration)
        if start is not None:
            return result, start
    raise ValueError(f"{scene['id']}: відсутній придатний уривок {duration} мс. Завдання {', '.join(prompts)}")


def scene_track(scene, span, next_span, fps, cache):
    start = milliseconds(span["start"], fps)
    duration = milliseconds(span["end"], fps) - start
    take, source = scene_take(scene, duration, cache)
    fade_in = milliseconds(span["start"] + span["overlap"], fps) - start
    fade_out = milliseconds(span["end"], fps) - milliseconds(next_span["start"], fps) if next_span else 0
    fade = min(FALLBACK_FADE_MS, duration // 2)
    track = {"file": take["wav"], "role": "music", "start_ms": start, "duration_ms": duration, "source_ms": source,
             "gain_db": SCENE_MUSIC_GAIN_DB, "fade_in_ms": fade_in or fade, "fade_out_ms": fade_out or fade}
    return track, {"scene": scene["id"], **track, "prompt_id": take["prompt_id"],
                   "cached": take["cached"], "engine": take["engine"]}


def prepare_music(project, spans, fps, base, cache, roles):
    if not roles["music"]:
        return [], []
    scenes = project["scenes"]
    selected = [index for index, scene in enumerate(scenes) if "music_prompt" in scene]
    soundtrack = project.get("soundtrack")
    if not selected and soundtrack is None:
        return [], []
    input_tracks = [*project.get("audio", []), *(track for scene in scenes for track in scene.get("audio", []))]
    if (selected and soundtrack is not None) or any(track["role"] == "music" for track in input_tracks):
        raise ValueError("Виберіть одне джерело музики: music_prompt, soundtrack або готові доріжки audio")
    if soundtrack is not None:
        track = sound_stem(soundtrack, base, cache / "music-mix", milliseconds(spans[-1]["end"], fps))
        return [track], [{**track, "file": str(track["file"])}]
    tracks, report = [], []
    for index in selected:
        next_span = spans[index + 1] if index + 1 < len(spans) else None
        track, detail = scene_track(scenes[index], spans[index], next_span, fps, cache / "music-synthesis")
        tracks.append(track)
        report.append(detail)
    return tracks, report
