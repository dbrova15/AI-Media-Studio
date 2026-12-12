"""Посемплова перевірка SFX та вимірювання тиші й стиків."""

import math

import numpy as np


def db(value):
    return round(20 * math.log10(float(value)), 3) if value > 0 else None


def peak(pcm):
    return float(np.max(np.abs(pcm), initial=0))


def active_bounds(pcm, rate, threshold_db, window_ms=5):
    width = max(1, round(rate * window_ms / 1000))
    starts = np.arange(0, len(pcm), width)
    level = np.maximum.reduceat(np.max(np.abs(pcm), axis=1), starts)
    active = np.flatnonzero(level >= 10 ** (threshold_db / 20))
    if not len(active):
        return None
    return int(starts[active[0]]), min(len(pcm), int(starts[active[-1]]) + width)


def measure(pcm, rate, threshold_db=-48):
    if not len(pcm) or pcm.ndim != 2:
        raise ValueError("Аудіопотік порожній або має неочікувану форму.")
    finite = np.isfinite(pcm)
    valid = bool(finite.all())
    result = {"seconds": len(pcm) / rate, "frames": len(pcm), "rate": rate,
              "channels": pcm.shape[1], "finite": valid,
              "nan_samples": int(np.isnan(pcm).sum()), "inf_samples": int(np.isinf(pcm).sum())}
    if not valid:
        return result
    bounds = active_bounds(pcm, rate, threshold_db)
    begin, end = bounds if bounds else (len(pcm), len(pcm))
    return {**result, "peak_dbfs": db(peak(pcm)), "clipped_samples": int((np.abs(pcm) >= 1).sum()),
            "silence_threshold_dbfs": threshold_db, "leading_silence_ms": 1000 * begin / rate,
            "trailing_silence_ms": 1000 * (len(pcm) - end) / rate if bounds else 1000 * len(pcm) / rate,
            "active_seconds": (end - begin) / rate, "active_bounds_samples": bounds}


def seam(pcm, rate):
    window = min(len(pcm), max(1, round(rate * .025)))
    first = float(np.sqrt(np.mean(pcm[:window] ** 2)))
    last = float(np.sqrt(np.mean(pcm[-window:] ** 2)))
    return {"jump_dbfs": db(peak(pcm[0] - pcm[-1])),
            "start_rms_dbfs": db(first), "end_rms_dbfs": db(last)}
