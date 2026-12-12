"""Єдина локальна CLI для виробництва медіа."""

import argparse
import json
from pathlib import Path
import sys

from .audio import mix_tracks
from .music import cli as music_cli
from .music.montage import enabled_tracks, roles_for
from .sfx import cli as sfx_cli
from .tracks import absolute_tracks
from .project import render
from .qwen import cli as qwen_cli
from .runtime import probe, read_json, write_json
from .timeline import FORMATS
from .voice import speak, subtitles, transcribe, voices
from .voice_studio import list_engines, synthesize_request
from .wan import PROFILES, graph_for


def parser():
    cli = argparse.ArgumentParser(description="Локальне виробництво зображень, відео і звуку")
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("comfy", help="Генерація та редагування через чинний ComfyUI CLI")
    music_cli.add_commands(sub)
    sfx_cli.add_commands(sub)
    sub.add_parser("voices", help="Список локальних голосів Piper")
    voice_studio = sub.add_parser("voice", help="Локальний багатомодельний синтез")
    voice_commands = voice_studio.add_subparsers(dest="voice_command", required=True)
    voice_commands.add_parser("engines", help="Моделі, голоси та підтримувані параметри")
    synthesize = voice_commands.add_parser("synthesize", help="WAV і таймінги з єдиного JSON-запиту")
    synthesize.add_argument("request", type=Path)
    qwen_cli.add_commands(voice_commands)
    wan = sub.add_parser("wan-graph", help="Підготувати API-граф Wan за профілем")
    wan.add_argument("profile", choices=PROFILES)
    wan.add_argument("mode", choices=["image-to-video", "text-to-video"])
    wan.add_argument("output", type=Path)
    video = sub.add_parser("render", help="Рендер монтажного JSON")
    video.add_argument("project", type=Path)
    video.add_argument("output", type=Path)
    video.add_argument("--format", choices=FORMATS)
    video.add_argument("--cache", type=Path)
    video.add_argument("--without-captions", action="store_true", help="Зберегти SRT і VTT без підписів у кадрі")
    tts = sub.add_parser("speak", help="Синтез із WAV, JSON, SRT і VTT")
    tts.add_argument("request", type=Path)
    tts.add_argument("output", type=Path)
    stt = sub.add_parser("transcribe", help="Faster-Whisper з таймінгами слів")
    stt.add_argument("audio", type=Path)
    stt.add_argument("output_prefix", type=Path)
    stt.add_argument("--language", choices=["uk", "en"])
    audio = sub.add_parser("mix", help="Зведення доріжок із локального JSON")
    audio.add_argument("project", type=Path)
    audio.add_argument("output", type=Path)
    info = sub.add_parser("probe", help="Відомості FFprobe")
    info.add_argument("media", type=Path)
    return cli


def execute(args):
    if args.command == "music":
        return music_cli.execute(args)
    if args.command == "sfx":
        return sfx_cli.execute(args)
    if args.command == "voices":
        return voices()
    if args.command == "voice":
        if args.voice_command == "engines":
            return list_engines()
        if args.voice_command == "synthesize":
            return synthesize_request(args.request)
        return qwen_cli.execute(args)
    if args.command == "wan-graph":
        require_new([args.output])
        write_json(args.output, graph_for(args.profile, args.mode))
        return {"output": str(args.output)}
    if args.command == "probe":
        return probe(args.media)
    if args.command == "render":
        result = render(args.project, args.output, args.cache, args.format,
                        include_captions=not args.without_captions)
        return {name: result[name] for name in ("format", "scenes", "wall_seconds", "music") if name in result}
    if args.command == "speak":
        require_new([args.output, *(args.output.with_suffix(f".{ext}") for ext in ("json", "srt", "vtt"))])
        result = speak(read_json(args.request), args.output)
        subtitles(args.output.with_suffix(""), result["segments"])
        return result
    if args.command == "transcribe":
        prefix = args.output_prefix
        require_new([Path(f"{prefix}.{ext}") for ext in ("json", "srt", "vtt")])
        result = transcribe(args.audio, args.language)
        write_json(Path(f"{prefix}.json"), result)
        subtitles(prefix, result["segments"])
        return result
    plan = read_json(args.project)
    tracks = list(absolute_tracks(enabled_tracks(plan["audio"], roles_for(plan)), args.project.parent,
                                  timeline_duration=plan["duration_ms"]))
    mix_tracks(tracks, plan["duration_ms"], args.output)
    return {"output": str(args.output)}


def require_new(paths):
    for path in paths:
        if path.exists():
            raise FileExistsError(path)
    paths[0].parent.mkdir(parents=True, exist_ok=True)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "comfy":
        from studio.cli import main as comfy_main
        return comfy_main(argv[1:])
    try:
        result = execute(parser().parse_args(argv))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"Помилка: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result.get("status") == "error") if isinstance(result, dict) else 0


if __name__ == "__main__":
    raise SystemExit(main())
