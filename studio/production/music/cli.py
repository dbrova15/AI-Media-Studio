"""Команди незалежної Music Studio."""

from pathlib import Path
import shutil
import tempfile

from ..runtime import read_json
from . import approved_wav, benchmark, change_status, engine_status, generate, import_audio, inspect, list_tracks, mix_soundtrack
from .engines import STABLE


def add_commands(commands):
    music = commands.add_parser("music", help="Локальна генерація, бібліотека і монтаж музики")
    actions = music.add_subparsers(dest="music_command", required=True)
    actions.add_parser("generate", help="Згенерувати один або кілька дублів").add_argument("request", type=Path)
    actions.add_parser("engines", help="Перевірити доступні музичні рушії та файли моделі")
    actions.add_parser("edit", help="Створити новий дубль із референсу").add_argument("request", type=Path)
    imported = actions.add_parser("import", help="Додати музичний файл із підтвердженими правами")
    imported.add_argument("audio", type=Path)
    imported.add_argument("request", type=Path)
    actions.add_parser("list", help="Переглянути бібліотеку").add_argument("--project")
    actions.add_parser("inspect", help="Метадані й дублі композиції").add_argument("composition")
    approve = actions.add_parser("approve", help="Затвердити конкретний дубль")
    approve.add_argument("composition")
    approve.add_argument("take")
    actions.add_parser("archive", help="Архівувати композицію").add_argument("composition")
    reuse = actions.add_parser("use", help="Отримати шлях або копію затвердженого WAV")
    reuse.add_argument("composition")
    reuse.add_argument("--output", type=Path)
    metrics = actions.add_parser("benchmark", help="Синтез і вимірювання ресурсів вибраного рушія")
    metrics.add_argument("request", type=Path)
    metrics.add_argument("output", type=Path)
    metrics.add_argument("--server-pid", type=int)
    sound = actions.add_parser("mix", help="Звести окремий музичний таймлайн")
    sound.add_argument("plan", type=Path)
    sound.add_argument("output", type=Path)
    sound.add_argument("--cache", type=Path)


def execute(args):
    match args.music_command:
        case "generate":
            return generate(read_json(args.request))
        case "engines":
            return engine_status()
        case "edit":
            request = read_json(args.request)
            if request.get("method") not in ("audio_to_audio", "continuation", "inpainting"):
                raise ValueError("Вкажіть method: audio_to_audio, continuation або inpainting.")
            return generate({**request, "engine": STABLE})
        case "import":
            return import_audio(args.audio, read_json(args.request))
        case "list":
            return {"compositions": list(list_tracks(project=args.project))}
        case "inspect":
            return inspect(args.composition)
        case "approve":
            return change_status(args.composition, "approved", take_id=args.take)
        case "archive":
            return change_status(args.composition, "archived")
        case "use":
            source = approved_wav(args.composition)
            if args.output is None:
                return {"file": str(source)}
            args.output.parent.mkdir(parents=True, exist_ok=True)
            if args.output.exists():
                raise FileExistsError(args.output)
            with tempfile.TemporaryDirectory(dir=args.output.parent) as temporary:
                target = Path(temporary) / "music.wav"
                shutil.copyfile(source, target)
                target.rename(args.output)
            return {"file": str(args.output.resolve())}
        case "benchmark":
            return benchmark(read_json(args.request), args.output, args.server_pid)
        case "mix":
            return mix_soundtrack(args.plan, args.output, cache=args.cache)
    raise ValueError("Невідома команда Music Studio")
