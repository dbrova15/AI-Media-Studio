"""Команди синтезу, бібліотеки, вимірювань і монтажу через Voice Studio."""

from pathlib import Path
import subprocess
from uuid import uuid4

from ..runtime import read_json
from . import profiles, runtime, scene, service


def add_commands(commands):
    for name, help_text in (
        ("design", "Створити голос за описом"), ("clone", "Зареєструвати дозволений референс"),
        ("generate", "Озвучити текст голосовим профілем"), ("generate-batch", "Озвучити набір текстів"),
        ("benchmark", "Синтез із вимірюваннями без кешу"),
    ):
        commands.add_parser(name, help=help_text).add_argument("request", type=Path)
    commands.add_parser("list", help="Бібліотека голосових профілів і моделі")
    commands.add_parser("inspect", help="Перевірити профіль і його файли").add_argument("voice_id")
    status = commands.add_parser("set-status", help="Змінити статус голосового профілю")
    status.add_argument("voice_id")
    status.add_argument("status", choices=["approved", "archived"])
    fit = commands.add_parser("fit-scene", help="Підставити Master і таймінги в копію монтажу")
    fit.add_argument("project", type=Path)
    fit.add_argument("scene")
    fit.add_argument("result", type=Path)
    fit.add_argument("output", type=Path)
    fit.add_argument("--take")
    fit.add_argument("--delay-ms", type=int, default=0)
    fit.add_argument("--tail-ms", type=int, default=0)


def file_request(path):
    path = Path(path).resolve(strict=True)
    request = read_json(path)
    if not isinstance(request, dict):
        raise ValueError("Очікується JSON-об’єкт запиту")
    if "output_dir" in request:
        request["output_dir"] = path.parent / request["output_dir"]
    if isinstance(request.get("pronunciation_dictionary"), str):
        request["pronunciation_dictionary"] = read_json(path.parent / request["pronunciation_dictionary"])
    return request


def synthesize(path):
    request = file_request(path)
    if request.get("mode") == "voice_design":
        return service.design(request)
    return service.generate(request)


def execute(args):
    command = args.voice_command
    try:
        if command == "list":
            return service.success(profiles=[data for _, data in profiles.iter_profiles()],
                                   models=[runtime.model_info(kind) for kind in ("VoiceDesign", "Base")])
        if command in ("inspect", "set-status"):
            directory, record = (profiles.lookup(args.voice_id) if command == "inspect"
                                 else profiles.set_status(args.voice_id, args.status))
            return service.success(output_dir=str(directory), profile=record, model=record["model"],
                                   duration_ms=record["reference_duration_ms"])
        if command == "fit-scene":
            return service.success(**scene.fit(args.project, args.scene, args.result, args.output,
                                               args.take, args.delay_ms, args.tail_ms))
        request = file_request(args.request)
        if command == "design":
            return service.design(request)
        if command == "clone":
            return service.clone(request, args.request.resolve().parent)
        if command == "benchmark" and request.get("mode") == "voice_design":
            return service.design({**request, "use_cache": False})
        if command == "generate" and "items" in request or command == "generate-batch" and "items" not in request:
            raise ValueError("generate очікує text, generate-batch очікує items")
        return service.generate(request, force=command == "benchmark")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as problem:
        return {"status": "error", "job_id": uuid4().hex, "warnings": [],
                "errors": [{"type": type(problem).__name__, "message": str(problem)}]}
