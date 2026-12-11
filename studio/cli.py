"""Команди для локальних workflows."""

from __future__ import annotations

import argparse
import json
import logging
import math
from pathlib import Path
from uuid import UUID

from .comfy_client import DEFAULT_URL, ComfyClient, ComfyError, set_inputs

ROOT = Path(__file__).resolve().parents[1]


def positive_seconds(value: str) -> float:
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("Час має бути додатним скінченним числом.")
    return seconds


def load_workflow(path: Path) -> dict:
    graph = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(graph, dict) or not graph or not all(
        isinstance(node, dict) and {"inputs", "class_type"} <= node.keys()
        for node in graph.values()
    ):
        raise ComfyError(f"Файл {path} має містити API-граф.")
    return graph


def prepare_workflow(client: ComfyClient, args) -> dict:
    graph = load_workflow(args.workflow)
    values = {}
    if args.prompt is not None:
        prompts = [node for node, value in graph.items() if value.get("_meta", {}).get("title") == "Промпт"]
        if len(prompts) != 1:
            raise ComfyError("Потрібен один вузол із назвою «Промпт» або явний --set NODE.text=JSON.")
        values[prompts[0], "text"] = args.prompt
    for assignment in args.set:
        key, separate, raw_value = assignment.partition("=")
        node, dot, field = key.partition(".")
        if not (separate and dot and node and field):
            raise ComfyError("Формат параметра --set NODE.FIELD=JSON.")
        values[node, field] = json.loads(raw_value)
    graph = set_inputs(graph, values)
    image_inputs = {}
    for assignment in args.image:
        node, separate, filename = assignment.partition("=")
        if not separate or not filename or graph.get(node, {}).get("class_type") != "LoadImage":
            raise ComfyError("Формат --image NODE=PATH, де NODE є вузлом LoadImage.")
        source = Path(filename)
        if not source.is_file():
            raise ComfyError(f"Немає вхідного файла {source}.")
        image_inputs[node] = source
    return set_inputs(graph, {(node, "image"): client.upload(path) for node, path in image_inputs.items()})


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Керування локальною AI Media Studio")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--log", type=Path, help="Дописувати журнал до файла")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="Статус сервера")
    commands.add_parser("queue", help="Стан черги")
    upload = commands.add_parser("upload", help="Завантажити вхідне зображення")
    upload.add_argument("path", type=Path)
    run = commands.add_parser("run", help="Підготувати і поставити workflow у чергу")
    run.add_argument("workflow", type=Path)
    run.add_argument("--prompt")
    run.add_argument("--set", action="append", default=[], metavar="NODE.FIELD=JSON")
    run.add_argument("--image", action="append", default=[], metavar="NODE=PATH")
    run.add_argument("--submit-only", action="store_true")
    wait = commands.add_parser("wait", help="Очікувати відоме завдання та зберегти файли")
    wait.add_argument("prompt_id", type=lambda value: str(UUID(value)))
    for command in (run, wait):
        command.add_argument("--timeout", type=positive_seconds, default=900)
        command.add_argument("--results", type=Path, help="Тека копій результатів (типово jobs у сховищі студії)")
    args = parser.parse_args(argv)
    logging.basicConfig(filename=args.log, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    try:
        client = ComfyClient(args.url)
        if args.command == "status":
            value = client.status()
        elif args.command == "queue":
            value = client.queue()
        elif args.command == "upload":
            value = {"image": client.upload(args.path)}
        else:
            results = args.results
            if results is None and not getattr(args, "submit_only", False):
                storage = (ROOT / "studio" / "storage-root.txt").read_text(encoding="utf-8").strip()
                if not storage or not Path(storage).is_absolute():
                    raise ComfyError("У studio/storage-root.txt потрібен абсолютний шлях до сховища.")
                results = Path(storage) / "jobs"
            prompt_id = client.submit(prepare_workflow(client, args)) if args.command == "run" else args.prompt_id
            value = {"prompt_id": prompt_id}
            if not getattr(args, "submit_only", False):
                result = client.wait(prompt_id, timeout=args.timeout)
                destination = results / prompt_id
                files = client.download(result, destination)
                value["files"] = [str(path.resolve()) for path in files]
        print(json.dumps(value, indent=2, ensure_ascii=False))
        return 0
    except (ComfyError, OSError, ValueError) as exc:
        logging.error("%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
