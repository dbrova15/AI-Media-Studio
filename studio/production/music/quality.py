"""Монтажний WAV і об’єктивні показники звуку."""

import re

from ..runtime import probe, run, tool


PEAK_WINDOW_MS = 250


def make_wav(source, output):
    run([tool("ffmpeg"), "-v", "error", "-xerror", "-n", "-i", source,
         "-map", "0:a:0", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s24le", output])


def full_scale_windows(path, sample_rate, duration):
    samples = round(sample_rate * PEAK_WINDOW_MS / 1000)
    analysis = run([tool("ffmpeg"), "-v", "error", "-xerror", "-i", path, "-map", "0:a:0", "-af",
                    f"asetnsamples=n={samples}:p=0,astats=metadata=1:reset=1,"
                    "ametadata=print:key=lavfi.astats.Overall.Peak_level:file=-",
                    "-f", "null", "-"], capture=True)
    ranges = []
    for position, peak in re.findall(r"pts_time:(\S+)\s+lavfi\.astats\.Overall\.Peak_level=(\S+)", analysis):
        if float(peak) >= 0:
            start = round(float(position) * 1000)
            ranges.append([start, min(start + PEAK_WINDOW_MS, duration)])
    return ranges or [[0, duration]]


def inspect_audio(path):
    info = probe(path)
    stream = next((item for item in info["streams"] if item["codec_type"] == "audio"), None)
    if not stream:
        raise ValueError(f"Аудіопотік відсутній: {path}")
    duration = round(float(stream.get("duration", info["format"]["duration"])) * 1000)
    log = run([tool("ffmpeg"), "-hide_banner", "-nostats", "-xerror", "-i", path,
               "-map", "0:a:0", "-af", "silencedetect=noise=-50dB:d=0.35,astats=metadata=0:reset=0",
               "-f", "null", "-"], capture_stderr=True)
    peak = float(re.findall(r"Peak level dB: (\S+)", log)[-1])
    silence = [[round(float(start) * 1000), round(float(end) * 1000)] for start, end in re.findall(
        r"silence_start: (\S+).*?silence_end: (\S+)", log, flags=re.DOTALL)]
    rate = int(stream["sample_rate"])
    clipped = full_scale_windows(path, rate, duration) if peak >= 0 else []
    return {"duration_ms": duration, "sample_rate": rate, "channels": stream["channels"],
            "peak_dbfs": peak if peak > float("-inf") else None, "full_scale": peak >= 0,
            "silence": silence, "full_scale_windows": clipped}


def continuous_start(quality, duration):
    if quality["peak_dbfs"] is None:
        return None
    position = 0
    excluded = sorted([*quality["silence"], *quality["full_scale_windows"]])
    for begin, end in [*excluded, (quality["duration_ms"], quality["duration_ms"])]:
        if begin - position >= duration:
            return position
        position = max(position, end)
    return None
