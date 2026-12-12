"""Обробляє аудіо в установленому середовищі Stable Audio."""

import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf

from ..runtime import run, tool
from .quality import active_bounds, measure, peak, seam


DEFAULTS = {"trim_silence": False, "threshold_db": -48, "min_silence_ms": 20,
            "attack_pad_ms": 12, "tail_pad_ms": 35, "fade_in_ms": 0, "fade_out_ms": 0,
            "target_peak_db": None, "max_boost_db": 18, "channels": None, "rate": None,
            "loop_ms": None, "start_ms": None, "end_ms": None}
VORBIS_WRITE_BLOCK = 8192


def read_audio(path):
    try:
        return sf.read(path, dtype="float32", always_2d=True)
    except sf.LibsndfileError:
        with TemporaryDirectory() as temporary:
            decoded = Path(temporary) / "decoded.wav"
            run([tool("ffmpeg"), "-v", "error", "-xerror", "-n", "-i", path, "-map", "0:a:0",
                 "-c:a", "pcm_f32le", decoded], capture=True)
            return sf.read(decoded, dtype="float32", always_2d=True)


def options_for(options):
    if not isinstance(options, dict) or options.keys() - DEFAULTS.keys():
        raise ValueError("Невідомі або некоректні параметри обробки SFX.")
    opts = {**DEFAULTS, **options}
    limits = {"threshold_db": (-110, -1), "min_silence_ms": (0, 2000),
              "attack_pad_ms": (0, 2000), "tail_pad_ms": (0, 2000), "max_boost_db": (0, 40),
              "fade_in_ms": (0, 60000), "fade_out_ms": (0, 60000),
              "loop_ms": (1, 60000), "target_peak_db": (-60, 0),
              "start_ms": (0, 36000000), "end_ms": (0, 36000000)}
    for name, (minimum, maximum) in limits.items():
        value = opts[name]
        if value is None and DEFAULTS[name] is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value) or not minimum <= value <= maximum:
            raise ValueError(f"Некоректне значення {name}: {value!r}")
    channels = opts["channels"]
    if type(opts["trim_silence"]) is not bool or (channels is not None and (type(channels) is not int or channels not in (1, 2))):
        raise ValueError("trim_silence має бути логічним значенням, channels — 1 або 2.")
    if opts["rate"] is not None and (type(opts["rate"]) is not int or not 8000 <= opts["rate"] <= 192000):
        raise ValueError("Частота rate має бути цілою в межах 8–192 кГц.")
    return opts


def samples(ms, rate):
    return round(ms * rate / 1000)


def trim(pcm, rate, opts):
    begin = samples(opts["start_ms"] or 0, rate)
    end = len(pcm) if opts["end_ms"] is None else samples(opts["end_ms"], rate)
    if not 0 <= begin < end <= len(pcm):
        raise ValueError("Межі обрізання виходять за тривалість джерела.")
    if opts["trim_silence"]:
        bounds = active_bounds(pcm[begin:end], rate, opts["threshold_db"])
        if bounds:
            first, last = bounds
            remaining = end - begin
            right_margin = samples(opts["tail_pad_ms"], rate)
            left_margin = samples(opts["attack_pad_ms"], rate)
            minimum = samples(opts["min_silence_ms"], rate)
            if remaining - last >= right_margin + minimum:
                end = begin + last + right_margin
            if first >= left_margin + minimum:
                begin += first - left_margin
    return pcm[begin:end].copy(), [begin, end]


def format_audio(pcm, rate, channels, wanted_rate):
    channels = channels or pcm.shape[1]
    wanted_rate = wanted_rate or rate
    if channels == pcm.shape[1] and wanted_rate == rate:
        return pcm, rate
    with TemporaryDirectory() as temporary:
        source, target = (Path(temporary) / name for name in ("input.wav", "output.wav"))
        sf.write(source, pcm, rate, subtype="FLOAT")
        run([tool("ffmpeg"), "-v", "error", "-xerror", "-n", "-i", source,
             "-ac", channels, "-ar", wanted_rate, "-c:a", "pcm_f32le", target], capture=True)
        return sf.read(target, dtype="float32", always_2d=True)


def shape(pcm, rate, opts):
    fade_in = samples(opts["fade_in_ms"], rate)
    fade_out = samples(opts["fade_out_ms"], rate)
    if fade_in + fade_out > len(pcm) or (opts["loop_ms"] and (fade_in or fade_out)):
        raise ValueError("Перевірте тривалість fades. Для loop використовуйте кросфейд.")
    if fade_in:
        pcm[:fade_in] *= np.linspace(0, 1, fade_in, dtype=np.float32)[:, None]
    if fade_out:
        pcm[-fade_out:] *= np.linspace(1, 0, fade_out, dtype=np.float32)[:, None]
    if opts["loop_ms"]:
        crossfade = samples(opts["loop_ms"], rate)
        if crossfade < 2 or len(pcm) < 3 * crossfade:
            raise ValueError("Ділянка має бути щонайменше втричі довшою за кросфейд.")
        blend = np.linspace(0, 1, crossfade, dtype=np.float32)[:, None]
        middle = pcm[crossfade:-crossfade]
        edge = pcm[-crossfade:] * (1 - blend) + pcm[:crossfade] * blend
        pcm = np.concatenate((middle, edge))
    current_peak = peak(pcm)
    if opts["target_peak_db"] is not None and current_peak:
        gain = min(10 ** (opts["target_peak_db"] / 20) / current_peak, 10 ** (opts["max_boost_db"] / 20))
        pcm *= gain
    return pcm


def process(source, output, options):
    opts = options_for(options)
    pcm, rate = read_audio(source)
    raw = measure(pcm, rate, opts["threshold_db"])
    if not raw["finite"]:
        raise ValueError(f"Raw містить NaN ({raw['nan_samples']}) або Inf ({raw['inf_samples']}).")
    pcm, bounds = trim(pcm, rate, opts)
    pcm, rate = format_audio(pcm, rate, opts["channels"], opts["rate"])
    before = seam(pcm, rate) if opts["loop_ms"] else None
    pcm = shape(pcm, rate, opts)
    if not np.isfinite(pcm).all():
        raise ValueError("Обробка Master дала NaN або Inf.")
    sf.write(output, pcm, rate, subtype="FLOAT")
    encoded, encoded_rate = read_audio(output)
    if encoded_rate != rate or not np.array_equal(pcm, encoded):
        raise RuntimeError("Запис Master WAV змінив відліки.")
    result = {"raw": raw, "master": measure(encoded, rate, opts["threshold_db"]),
              "source_bounds_samples": bounds, "options": opts}
    if before is not None:
        result["loop"] = {"enabled": True, "offset_samples": 0, "end_samples": len(pcm),
                          "crossfade_ms": opts["loop_ms"], "before": before, "after": seam(encoded, rate)}
    return result


def export(source, path, options):
    audio, rate = read_audio(source)
    audio, rate = format_audio(audio, rate, options.get("channels"), options.get("rate"))
    if not np.isfinite(audio).all():
        raise ValueError("Експорт містить NaN або Inf.")
    vorbis = path.suffix.lower() == ".ogg"
    target = 10 ** (-1 / 20) if vorbis else 32766 / 32768
    if peak(audio) > target:
        audio *= target / peak(audio)
    if vorbis:
        # Запис довгого буфера одним викликом переповнює стек libsndfile у Windows.
        with sf.SoundFile(path, "x", samplerate=rate, channels=audio.shape[1], subtype="VORBIS") as stream:
            for offset in range(0, len(audio), VORBIS_WRITE_BLOCK):
                stream.write(audio[offset:offset + VORBIS_WRITE_BLOCK])
    else:
        sf.write(path, audio, rate, subtype="PCM_16")
    decoded, rate = read_audio(path)
    return {**measure(decoded, rate), "format": sf.info(path).subtype, "seam": seam(decoded, rate)}


if __name__ == "__main__":
    command, source_path, output_path = sys.argv[1:]
    operation = {"process": process, "export": export}[command]
    result = operation(Path(source_path), Path(output_path), json.load(sys.stdin))
    print(json.dumps(result, allow_nan=False))
