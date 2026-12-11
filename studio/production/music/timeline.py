"""Музичні фрагменти на незалежній шкалі та кеш суцільного міксу."""

import math
from pathlib import Path
import tempfile

from ..audio import mix_tracks
from ..runtime import file_hash, file_lock, key, probe
from .library import approved_wav


def milliseconds(value, field, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{field} має бути цілим числом не менше {minimum}")
    return value


def decibels(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Гучність має бути скінченним числом у дБ")
    return value


def automation_for(points, length):
    previous = -1
    for point in points:
        at = milliseconds(point["time_ms"], "Час автоматизації")
        decibels(point["gain_db"])
        if not previous < at <= length:
            raise ValueError("Точки гучності мають зростати й бути в межах фрагмента")
        previous = at
    return points


def source_for(clip, base):
    if ("file" in clip) == ("composition_id" in clip):
        raise ValueError("Вкажіть локальний файл або ID композиції")
    if "file" in clip:
        return (base / clip["file"]).resolve(strict=True)
    return approved_wav(clip["composition_id"], clip.get("take_id"))


def expand(clip, base):
    source = source_for(clip, base)
    available = math.floor(float(probe(source)["format"]["duration"]) * 1000 + .001)
    start = milliseconds(clip.get("source_start_ms", 0), "Початок джерела")
    end = milliseconds(clip.get("source_end_ms", available), "Кінець джерела", 1)
    position = milliseconds(clip.get("start_ms", 0), "Позиція музики")
    length = end - start
    if not 0 <= start < end <= available:
        raise ValueError(f"Фрагмент виходить за межі {source}")
    fades = [milliseconds(clip.get(f"fade_{edge}_ms", 0), f"Fade {edge}") for edge in ("in", "out")]
    repeat = milliseconds(clip.get("repeat", 1), "Кількість повторів", 1)
    splice = milliseconds(clip.get("repeat_crossfade_ms", 0), "Перекриття повтору")
    if repeat > 1 and not 0 < splice <= length // 2:
        raise ValueError("Для повторів потрібен crossfade до половини довжини фрагмента")
    if max(fades) > length:
        raise ValueError("Fade виходить за межі фрагмента")
    gain = decibels(clip.get("gain_db", 0))
    levels = automation_for(clip.get("automation", []), length)
    for index in range(repeat):
        yield {"file": source, "role": "music", "source_ms": start, "duration_ms": length,
               "start_ms": position + index * (length - splice), "gain_db": gain, "automation": levels,
               "fade_in_ms": splice if index else fades[0], "fade_out_ms": splice if index < repeat - 1 else fades[1]}


def validate_placement(tracks, total, silences):
    gaps, end, last, previous_end = [], 0, None, 0
    for track in tracks:
        start = track["start_ms"]
        stop = start + track["duration_ms"]
        if stop > total or stop <= end:
            raise ValueError("Музичний фрагмент виходить за шкалу або поглинається іншим фрагментом")
        if start > end:
            gaps.append((end, start))
        if start < end and (start < previous_end or end - start != track["fade_in_ms"] or
                            end - start != last["fade_out_ms"]):
            raise ValueError(f"Для перекриття у позиції {start} мс потрібен парний crossfade")
        last, previous_end, end = track, end, stop
    if end < total:
        gaps.append((end, total))
    expected = sorted((item["start_ms"], item["end_ms"]) for item in silences)
    if gaps != expected:
        raise ValueError(f"У музичній шкалі є неузгоджені інтервали тиші: {gaps}")


def build_tracks(plan, base, duration=None):
    total = milliseconds(plan.get("duration_ms", duration), "Тривалість музичної шкали", 1)
    if duration is not None and total > duration:
        raise ValueError("Тривалість музичної шкали перевищує хронометраж відео")
    tracks = sorted((track for clip in plan["clips"] for track in expand(clip, base)), key=lambda track: track["start_ms"])
    if not tracks:
        raise ValueError("До музичної шкали потрібен принаймні один фрагмент")
    validate_placement(tracks, total, plan.get("silences", []))
    return tracks, total


def sound_stem(plan, base, cache, duration=None):
    tracks, total = build_tracks(plan, base, duration)
    signature = [{**track, "file": file_hash(track["file"])} for track in tracks]
    cache.mkdir(parents=True, exist_ok=True)
    output = cache / f"{key([signature, total, file_hash(Path(__file__)), file_hash(Path(__file__).parents[1] / 'audio.py')])}.wav"
    with file_lock(output.with_suffix(".lock"), 120):
        if not output.is_file():
            with tempfile.TemporaryDirectory(dir=cache, prefix=".music-") as temporary:
                wav = Path(temporary) / "soundtrack.wav"
                mix_tracks(tracks, total, wav, normalize=False)
                wav.replace(output)
    return {"file": output, "role": "music", "duration_ms": total, "gain_db": decibels(plan.get("gain_db", -12))}


def mix_soundtrack(plan_file, output, *, cache=None):
    from .montage import enabled_tracks, roles_for
    from ..project import absolute_tracks
    from ..runtime import read_json

    plan_file, output = Path(plan_file).resolve(), Path(output).resolve()
    plan = read_json(plan_file)
    base = plan_file.parent
    cache = Path(cache).resolve() if cache else base / ".music-mix-cache"
    output.parent.mkdir(parents=True, exist_ok=True)
    roles = roles_for(plan)
    length = milliseconds(plan.get("duration_ms"), "Тривалість музичної шкали", 1)
    stem = sound_stem(plan, base, cache) if roles["music"] else None
    tracks = absolute_tracks(enabled_tracks(plan.get("audio", []), roles), base, duration=length)
    other = list(tracks)
    if any(track["role"] == "music" for track in other):
        raise ValueError("Вкажіть музику лише в кліпах музичного таймлайну")
    mix_tracks([stem, *other] if stem else other, length, output)
    return {"file": str(output), "duration_ms": length, "music_stem": str(stem["file"]) if stem else None}
