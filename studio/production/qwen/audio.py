"""Майстер WAV зі збереженням таймінгів і контрольованою гучністю."""

import json
import math

from ..runtime import probe, run, tool


def settings(values):
    defaults = {"sample_rate": 48000, "target_lufs": -23.0, "peak_dbtp": -1.5,
                "highpass_hz": None, "compress": False, "fade_ms": 0, "trim_start_ms": 0, "trim_end_ms": 0}
    if not isinstance(values, dict) or values.keys() - defaults.keys():
        raise ValueError("Невідомі налаштування WAV Master")
    options = {**defaults, **values}
    if options["sample_rate"] not in (None, 24000, 44100, 48000) or type(options["compress"]) is not bool:
        raise ValueError("Непідтримувана частота або значення compress")
    if any(type(options[key]) is not int or not 0 <= options[key] <= 2000
           for key in ("trim_start_ms", "trim_end_ms")):
        raise ValueError("Обрізання має бути цілим від 0 до 2000 мс")
    for name, low, high in (("target_lufs", -36, -12), ("peak_dbtp", -6, -0.1),
                            ("highpass_hz", 20, 200), ("fade_ms", 0, 300)):
        value = options[name]
        if value is None and name != "fade_ms":
            continue
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError(f"Значення {name} має бути в межах {low}–{high}")
    return options


def filter_chain(options, duration):
    filters = []
    if options["highpass_hz"]:
        filters.append(f"highpass=f={options['highpass_hz']}")
    if options["compress"]:
        filters.append("acompressor=threshold=0.125:ratio=2:attack=15:release=120")
    fade = min(options["fade_ms"] / 1000, duration / 2)
    if fade:
        filters.extend([f"afade=t=in:d={fade:.6f}", f"afade=t=out:st={duration - fade:.6f}:d={fade:.6f}"])
    return filters


def loudness(source, filters=()):
    chain = [*filters, "loudnorm=print_format=json"]
    report = run([tool("ffmpeg"), "-nostdin", "-hide_banner", "-i", source, "-af", ",".join(chain),
                  "-f", "null", "-"], capture_stderr=True)
    stats = json.loads(report[report.rindex("{"):report.rindex("}") + 1])
    return {name: float(stats[key]) for name, key in (("lufs", "input_i"), ("dbtp", "input_tp"))}


def master(source, output, options):
    duration = float(probe(source)["format"]["duration"])
    begin = options["trim_start_ms"] / 1000
    end = duration - options["trim_end_ms"] / 1000
    if end - begin < .1:
        raise ValueError("Після обрізання має лишитися щонайменше 100 мс аудіо")
    filters = [f"atrim=start={begin:.6f}:end={end:.6f}", "asetpts=PTS-STARTPTS"] if begin or end < duration else []
    filters.extend(filter_chain(options, end - begin))
    if options["sample_rate"]:
        filters.append(f"aresample={options['sample_rate']}")
    before = loudness(source, filters)
    gain = 0.0
    if math.isfinite(before["lufs"]) and options["target_lufs"] is not None:
        gain = options["target_lufs"] - before["lufs"]
    if math.isfinite(before["dbtp"]) and options["peak_dbtp"] is not None:
        gain = min(gain, options["peak_dbtp"] - before["dbtp"] - .1)
    filters.append(f"volume={gain:.6f}dB")
    run([tool("ffmpeg"), "-nostdin", "-v", "error", "-n", "-i", source, "-af", ",".join(filters),
         "-c:a", "pcm_s24le", output], capture=True)
    return {"gain_db": round(gain, 3), "raw_loudness": finite(before),
            "master_loudness": finite(loudness(output)), "master_duration_ms": round((end - begin) * 1000)}


def finite(values):
    return {key: value if math.isfinite(value) else None for key, value in values.items()}
