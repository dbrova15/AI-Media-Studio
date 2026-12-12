"""Розв’язання джерел і розміщення доріжок на таймлайні."""

from .runtime import probe


def source_for(track, base):
    if "sfx_id" not in track:
        return (base / track["file"]).resolve(strict=True)
    if "file" in track or track["role"] not in ("sfx", "ambience"):
        raise ValueError("sfx_id є джерелом доріжки sfx або ambience.")
    from .sfx.library import Library

    library = Library()
    return library.artifact(library.get(track["sfx_id"]), "master")


def absolute_tracks(tracks, base, offset=0, duration=None, *, timeline_duration=None):
    for track in tracks:
        start = track.get("start_ms", 0)
        source = source_for(track, base)
        placed = {**track, "file": source, "start_ms": offset + start}
        if start < 0:
            raise ValueError(f"Від’ємний час початку аудіо: {source}")
        repeats = track.get("repeat", 1)
        if type(repeats) is not int or repeats < 1:
            raise ValueError("repeat має бути додатним цілим числом.")
        is_sfx = "sfx_id" in track or repeats != 1
        limit = duration if duration is not None else timeline_duration if is_sfx else None
        if limit is None and not is_sfx:
            yield placed
            continue
        source_start = track.get("source_ms", 0)
        length = track.get("duration_ms")
        available = (round(float(probe(source)["format"]["duration"]) * 1000) - source_start
                     if length is None or is_sfx else None)
        remaining = None if limit is None else limit - start
        if length is None:
            length = available if remaining is None or repeats > 1 else min(remaining, available)
        if (length <= 0 or (remaining is not None and length * repeats > remaining)
                or (is_sfx and (source_start < 0 or length > available))):
            raise ValueError(f"Аудіодоріжка виходить за межі джерела або монтажу: {source}")
        for repeat in range(repeats):
            part = {**placed, "start_ms": offset + start + repeat * length, "duration_ms": length}
            if repeats > 1:
                part["fade_in_ms"] = track.get("fade_in_ms", 0) if repeat == 0 else 0
                part["fade_out_ms"] = track.get("fade_out_ms", 0) if repeat == repeats - 1 else 0
            yield part
