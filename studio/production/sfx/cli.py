"""Команди локальної студії звукових ефектів."""

from pathlib import Path

from ..runtime import ROOT, read_json
from .export import export_pack
from .generation import prepare, run_batch
from .library import CATEGORIES, STATUSES, Library, library_root
from .models import status


def add_commands(parent):
    sfx = parent.add_parser("sfx", help="Локальна генерація, обробка й бібліотека звукових ефектів")
    sfx.add_argument("--library", type=Path, help="Явний корінь бібліотеки SFX")
    commands = sfx.add_subparsers(dest="sfx_command", required=True)
    commands.add_parser("engines", help="Наявні моделі й доступні профілі")
    descriptions = {"generate": "Згенерувати звук", "generate-batch": "Виконати пакет запитів",
                    "variations": "Згенерувати варіації", "edit": "Редагувати підтверджене джерело",
                    "import": "Імпортувати аудіо з підтвердженими правами",
                    "export": "Створити Godot-пакет за маніфестом"}
    for name, help_text in descriptions.items():
        command = commands.add_parser(name, help=help_text)
        command.add_argument("request", type=Path)
        if name == "export":
            command.add_argument("destination", type=Path)
    for name in ("inspect", "approve", "archive"):
        commands.add_parser(name).add_argument("id")
    listing = commands.add_parser("list", help="Переглянути записи")
    listing.add_argument("--project")
    listing.add_argument("--category", choices=CATEGORIES)
    listing.add_argument("--status", choices=STATUSES)
    trim = commands.add_parser("trim", help="Створити обрізану чернетку з окремим ID")
    trim.add_argument("id")
    trim.add_argument("--start-ms", type=float)
    trim.add_argument("--end-ms", type=float)
    trim.add_argument("--threshold-db", type=float, default=-48)
    normalize = commands.add_parser("normalize", help="Створити чернетку з піковою нормалізацією")
    normalize.add_argument("id")
    normalize.add_argument("--peak-db", type=float, default=-2)
    normalize.add_argument("--max-boost-db", type=float, default=18)
    loop = commands.add_parser("make-loop", help="Підготувати цикл з кросфейдом")
    loop.add_argument("id")
    loop.add_argument("--crossfade-ms", type=float, default=250)
    loop.add_argument("--start-ms", type=float)
    loop.add_argument("--end-ms", type=float)
    benchmark = commands.add_parser("benchmark", help="Контрольний прогін і порівняння моделей")
    benchmark.add_argument("plan", type=Path, nargs="?",
                           default=ROOT / "runs/sfx-studio-benchmark/prompts.json")
    benchmark.add_argument("--report-dir", type=Path)
    benchmark.add_argument("--media-dir", type=Path)
    benchmark.add_argument("--smoke-only", action="store_true")
    benchmark.add_argument("--allow-partial", action="store_true", help="Генерувати набір для доступної моделі")


def generate_items(library, command, request, base):
    if command == "generate-batch":
        if not isinstance(request.get("items"), list) or not request["items"]:
            raise ValueError("Пакетний запит потребує непорожнього items.")
        common = request.get("defaults", {})
        return [job for item in request["items"] for job in prepare(library, {**common, **item}, base)]
    if command == "variations" and not {"variants", "seeds"} & request.keys():
        request = {**request, "variants": 3}
    if command == "edit" and request.get("method", "text_to_audio") == "text_to_audio":
        raise ValueError("Для edit вкажіть audio_to_audio, continuation або inpainting.")
    return prepare(library, request, base)


def execute(args):
    command = args.sfx_command
    if command == "engines":
        return status()
    if command == "benchmark":
        from .benchmark import run_benchmark

        media = args.media_dir or library_root().parent / "projects/sfx-studio-benchmark"
        return run_benchmark(args.plan, args.report_dir or args.plan.resolve().parent, media,
                             smoke_only=args.smoke_only, allow_partial=args.allow_partial)
    library = Library(args.library)
    if command == "list":
        return list(library.records(project=args.project, category=args.category, status=args.status))
    if command == "inspect":
        return library.inspect(args.id)
    if command in ("approve", "archive"):
        return library.set_status(args.id, "approved" if command == "approve" else "archived")
    if command == "trim":
        options = {"start_ms": args.start_ms, "end_ms": args.end_ms, "threshold_db": args.threshold_db,
                   "trim_silence": args.start_ms is None and args.end_ms is None}
        return library.derive(args.id, options)
    if command == "normalize":
        return library.derive(args.id, {"target_peak_db": args.peak_db, "max_boost_db": args.max_boost_db})
    if command == "make-loop":
        options = {"loop_ms": args.crossfade_ms, "start_ms": args.start_ms, "end_ms": args.end_ms}
        return library.derive(args.id, options)
    request = read_json(args.request)
    base = args.request.resolve().parent
    if command == "import":
        return library.import_audio({**request, "file": base / request["file"]})
    if command == "export":
        return export_pack(library, request, args.destination)
    return run_batch(library, generate_items(library, command, request, base))
