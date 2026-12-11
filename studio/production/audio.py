"""Підготовка доріжок і фінальне зведення FFmpeg."""

import json
import math
from pathlib import Path
import tempfile
import wave

from .runtime import probe, run, tool


SAMPLE_RATE = 48000
DUCK_FRAME_SAMPLES = 1024


def seconds(ms):
    return f"{ms / 1000:.9f}"


def volume_filter(gain, automation):
    if not automation:
        return f"volume={gain}dB"
    points = [(point["time_ms"], point["gain_db"]) for point in automation]
    expression = str(points[-1][1])
    for (start, level), (end, next_level) in reversed(list(zip(points, points[1:]))):
        left, right = seconds(start), seconds(end)
        ramp = f"{level}+({next_level - level})*(t-{left})/({right}-{left})"
        expression = f"if(lt(t,{right}),{ramp},{expression})"
    first, level = points[0]
    return f"volume='pow(10,({gain}+if(lt(t,{seconds(first)}),{level},{expression}))/20)':eval=frame"


def track_filter(index, track):
    duration = track["duration_ms"]
    source = track.get("source_ms", 0)
    delay = track.get("start_ms", 0)
    fade_in = track.get("fade_in_ms", 0)
    fade_out = track.get("fade_out_ms", 0)
    if min(source, delay, fade_in, fade_out) < 0 or duration <= 0:
        raise ValueError("Перевірте тривалість і зсуви аудіодоріжки")
    if max(fade_in, fade_out) > duration:
        raise ValueError("Плавний вступ або завершення перевищує тривалість доріжки")
    filters = [
        f"atrim=start={seconds(source)}:duration={seconds(duration)}",
        "asetpts=PTS-STARTPTS", "aformat=sample_rates=48000:channel_layouts=stereo",
        volume_filter(float(track.get('gain_db', 0)), track.get("automation", [])),
    ]
    if fade_in:
        filters.append(f"afade=t=in:d={seconds(fade_in)}")
    if fade_out:
        filters.append(f"afade=t=out:st={seconds(duration-fade_out)}:d={seconds(fade_out)}")
    filters.extend([f"adelay={int(delay)}:all=1", "asetpts=N/SR/TB"])
    return f"[{index}:a]{','.join(filters)}[track{index}]"


def normalized_wav(ffmpeg, source, output, duration):
    analysis = run([ffmpeg, "-hide_banner", "-nostats", "-i", source,
                    "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
                    "-f", "null", "-"], capture_stderr=True)
    start = analysis.index("{", analysis.index("Parsed_loudnorm"))
    levels, _ = json.JSONDecoder().raw_decode(analysis[start:])
    loudness, peak = float(levels["input_i"]), float(levels["input_tp"])
    gain = min(-16 - loudness, -1.5 - peak) if math.isfinite(loudness) and math.isfinite(peak) else 0
    run([ffmpeg, "-v", "error", "-n", "-i", source,
         "-af", f"volume={gain:.6f}dB,apad,atrim=duration={duration}",
         "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", output])


def mix_tracks(tracks, duration_ms, output, *, normalize=True):
    if duration_ms <= 0:
        raise ValueError("Тривалість зведення має бути додатною")
    roles = {"voice": [], "music": [], "ambience": [], "sfx": []}
    filters = []
    args = [tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-n"]
    for index, item in enumerate(tracks):
        track = dict(item)
        if "duration_ms" not in track:
            track["duration_ms"] = round(float(probe(track["file"])["format"]["duration"]) * 1000)
            track["duration_ms"] -= track.get("source_ms", 0)
        args.extend(["-i", track["file"]])
        roles[track["role"]].append(f"[track{index}]")
        filters.append(track_filter(index, track))
    duration = seconds(duration_ms)
    if not tracks:
        if output.exists():
            raise FileExistsError(output)
        with wave.open(str(output), "wb") as silence:
            silence.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
            for offset in range(0, duration_ms, 1000):
                silence.writeframesraw(bytes(min(1000, duration_ms - offset) * 192))
        return
    active = []
    ducking = bool(roles["voice"] and roles["music"])
    sample_count = duration_ms * SAMPLE_RATE // 1000
    padded = math.ceil(sample_count / DUCK_FRAME_SAMPLES) * DUCK_FRAME_SAMPLES
    for role, inputs in roles.items():
        if inputs:
            combine = f"amix=inputs={len(inputs)}:normalize=0," if len(inputs) > 1 else ""
            if ducking and role in ("voice", "music"):
                # Однакові аудіоблоки не дають sidechain обірвати музику на останньому блоці голосу.
                length = (f"atrim=end_sample={sample_count},apad=whole_len={padded},"
                          f"asetnsamples=n={DUCK_FRAME_SAMPLES}:p=1")
            else:
                length = f"apad,atrim=duration={duration}"
            filters.append(f"{''.join(inputs)}{combine}{length}[{role}]")
            active.append(f"[{role}]")
    if ducking:
        filters.extend([
            "[voice]asplit=2[vox][key]",
            "[music][key]sidechaincompress=threshold=0.035:ratio=8:attack=30:release=280[ducked]",
        ])
        active = ["[vox]", "[ducked]", *(label for label in active if label not in ("[voice]", "[music]"))]
    combine = f"amix=inputs={len(active)}:normalize=0," if len(active) > 1 else ""
    filters.append(f"{''.join(active)}{combine}apad,atrim=duration={duration}[master]")
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        intermediate = Path(scratch) / "mix.wav"
        run([*args, "-filter_complex", ";".join(filters), "-map", "[master]",
             "-ar", "48000", "-ac", "2", "-c:a", "pcm_f32le", intermediate])
        if normalize:
            normalized_wav(args[0], intermediate, output, duration)
        else:
            if output.exists():
                raise FileExistsError(output)
            intermediate.rename(output)
