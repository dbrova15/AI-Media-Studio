"""Часові й спектральні вимірювання Raw і Master в ізольованому Python."""

import json
import subprocess

import numpy as np
import soundfile as sf

from ..runtime import file_hash, probe, read_json, run, tool, write_json
from .engines import STABLE_PROFILE


FFT_SIZE = 4096
ACTIVITY_DB = -50
BANDS = ((0, 250), (250, 2000), (2000, 4000), (4000, 8000), (8000, 12000), (12000, 24000))


def decibels(power):
    return 10 * np.log10(np.maximum(power, 1e-30))


def activity(pcm, rate):
    hop = rate // 10
    starts = np.arange(0, len(pcm), hop)
    power = np.add.reduceat(np.square(pcm, dtype=np.float64).sum(axis=1), starts)
    lengths = np.diff(np.r_[starts, len(pcm)])
    levels = decibels(power / (lengths * pcm.shape[1]))
    thresholds = {}
    for threshold in (-40, -50, -60):
        active = np.flatnonzero(levels >= threshold)
        begin = starts[active[0]] / rate if len(active) else None
        end = (starts[active[-1]] + lengths[active[-1]]) / rate if len(active) else 0
        thresholds[str(threshold)] = {"first_s": begin, "last_s": end, "trailing_s": len(pcm)/rate - end,
                                      "active_s": float(lengths[active].sum() / rate),
                                      "span_s": end - begin if begin is not None else 0}
    return starts / rate, levels, thresholds


def spectrum(pcm, rate):
    hann = np.hanning(FFT_SIZE)
    frames = np.lib.stride_tricks.sliding_window_view(pcm, FFT_SIZE, axis=0)[::FFT_SIZE // 2]
    psd = np.zeros(FFT_SIZE // 2 + 1)
    count = 0
    for start in range(0, len(frames), 128):
        block = frames[start:start + 128]
        active = block[decibels(np.mean(np.square(block, dtype=np.float64), axis=(1, 2))) >= ACTIVITY_DB]
        if len(active):
            power = np.abs(np.fft.rfft(active * hann, axis=-1)) ** 2
            psd += power.sum(axis=(0, 1))
            count += len(active) * pcm.shape[1]
    if count:
        psd /= count * rate * np.square(hann).sum()
        psd[1:-1] *= 2
    return np.fft.rfftfreq(FFT_SIZE, 1/rate), psd


def bands(frequency, psd):
    total = float(psd.sum())
    if not total:
        raise ValueError("Спектр активного звуку порожній")
    shares = {f"{low}-{high}": float(100 * psd[(frequency >= low) & (frequency < high)].sum() / total)
              for low, high in BANDS}
    cdf = np.cumsum(psd) / total
    return shares, {str(p): float(np.interp(p, cdf, frequency)) for p in (.95, .99)}


def measure(path, pcm, rate):
    starts, levels, thresholds = activity(pcm, rate)
    quiet = np.flatnonzero(np.diff(np.r_[False, levels < -50, False]))
    boundaries = np.r_[starts, len(pcm) / rate]
    gaps = [
        [float(boundaries[start]), float(boundaries[end])]
        for start, end in quiet.reshape(-1, 2)
        if 0 < start and end < len(starts) and end - start >= 5
    ]
    frequency, psd = spectrum(pcm, rate)
    band_shares, rolloff = bands(frequency[frequency < 22050], psd[frequency < 22050])
    log = run([tool("ffmpeg"), "-hide_banner", "-nostats", "-xerror", "-i", path,
               "-map", "0:a:0", "-af", "loudnorm=print_format=json", "-f", "null", "-"],
              capture_stderr=True)
    loudness = json.loads(log[log.rindex("{"):log.rindex("}") + 1])
    metadata = probe(path)["streams"][0]
    if metadata["codec_name"] != "pcm_f32le" or metadata["channels"] != 2:
        raise ValueError(f"{path}: очікується стерео PCM Float32.")
    return {
        "sha256": file_hash(path), "bytes": path.stat().st_size, "sample_rate": rate,
        "channels": 2, "samples": len(pcm), "seconds": len(pcm) / rate,
        "nonfinite_samples": 0, "peak": float(np.max(np.abs(pcm))),
        "full_scale_or_higher_samples": int(np.count_nonzero(np.abs(pcm) >= 1)),
        "lufs_integration": float(loudness["input_i"]), "true_peak_dbtp": float(loudness["input_tp"]),
        "activity": thresholds, "internal_gaps_at_minus_50_dbfs": gaps,
        "band_shares_pct": band_shares, "rolloff_hz": rolloff,
    }


def read_audio(path):
    pcm, rate = sf.read(path, dtype="float32", always_2d=True)
    if pcm.shape[1] != 2 or not len(pcm) or not np.isfinite(pcm).all():
        raise ValueError(f"{path}: невалідні аудіодані або канали.")
    return pcm, rate


def analyze(folder):
    raw, master = folder / "Raw.wav", folder / "Master.wav"
    resampler = read_json(STABLE_PROFILE)["master_filter"]
    raw_pcm, raw_rate = read_audio(raw)
    if raw_rate != 44100:
        raise ValueError(f"Вихід очікував 44 100 Гц, отримано {raw_rate} Гц.")
    converter = [tool("ffmpeg"), "-v", "error", "-xerror", "-i", raw, "-map", "0:a:0",
                 "-af", resampler, "-c:a", "pcm_f32le"]
    if not master.exists():
        pending = master.with_suffix(".pending.wav")
        run([*converter, "-y", pending])
        pending.replace(master)
    master_pcm, master_rate = read_audio(master)
    if master_rate != 48000 or len(master_pcm) != round(len(raw_pcm) * master_rate / raw_rate):
        raise ValueError("Master має неузгоджену тривалість або частоту дискретизації.")
    expected = subprocess.run(
        [str(arg) for arg in [*converter, "-f", "f32le", "pipe:1"]], capture_output=True, check=True,
    ).stdout
    if not np.array_equal(np.frombuffer(expected, "<f4").reshape(-1, 2), master_pcm):
        raise ValueError("Master посемплово відрізняється від контрольного ресемплінгу Raw.")
    result = {
        "spectrum_limit_hz": 22050,
        "master_resampler": resampler,
        "master_resampled_reference_equal": True,
        "raw": measure(raw, raw_pcm, raw_rate),
        "master": measure(master, master_pcm, master_rate),
    }
    write_json(folder / "Analysis.json", result)
    return result
