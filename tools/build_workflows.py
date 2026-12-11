"""Зберігає пари UI/API графів та перевіряє їх за локальним /object_info."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from .workflow_graphs import build_graphs

ROOT = Path(__file__).resolve().parents[1]
WIDGET_TYPES = {"INT", "FLOAT", "STRING", "BOOLEAN", "COMBO", "COMFY_DYNAMICCOMBO_V3"}


def fields(schema, provided, prefix=""):
    for group in ("required", "optional"):
        for name, definition in schema.get(group, {}).items():
            kind = definition[0]
            options = definition[1] if len(definition) > 1 else {}
            key = f"{prefix}{name}"
            if options.get("hidden"):
                continue
            yield key, kind, options, group == "required"
            if kind == "COMFY_DYNAMICCOMBO_V3" and key in provided:
                choice = next((item for item in options["options"] if item["key"] == provided[key]), None)
                if choice is None:
                    raise ValueError(f"Недійсна опція {key}={provided[key]}.")
                yield from fields(choice["inputs"], provided, f"{key}.")


def api_link(value):
    return isinstance(value, list)


def validate_widget(key, kind, options, value):
    if isinstance(kind, list):
        models_or_inputs = {"ckpt_name", "unet_name", "clip_name", "vae_name", "image"}
        if key not in models_or_inputs and value not in kind:
            raise ValueError(f"Неочікуване значення {key}={value}.")
        return
    types = {"INT": (int,), "FLOAT": (int, float), "STRING": (str,), "BOOLEAN": (bool,)}
    if kind in types and type(value) not in types[kind]:
        raise ValueError(f"Некоректний тип {key}={value}.")
    if kind == "COMBO" and value not in options["options"]:
        raise ValueError(f"Неочікуване значення {key}={value}.")
    if kind in {"INT", "FLOAT"} and not options.get("min", value) <= value <= options.get("max", value):
        raise ValueError(f"Значення {key}={value} поза діапазоном.")


def convert(graph, schema):
    declared = {}
    for identifier, node in graph.items():
        kind, provided = node["class_type"], node["inputs"]
        inputs = fields(schema[kind]["input"], provided)
        declared[identifier] = {key: (tag, options, required) for key, tag, options, required in inputs}
        for key, (_, _, required) in declared[identifier].items():
            if required and key not in provided:
                raise ValueError(f"{kind} #{identifier}: відсутній обов'язковий вхід {key}.")
        unknown = provided.keys() - declared[identifier].keys()
        if unknown:
            raise ValueError(f"{kind} #{identifier}: невідомі поля {sorted(unknown)}.")

    rows = defaultdict(int)
    ranks = {}

    def rank(identifier):
        if identifier not in ranks:
            parents = [rank(value[0]) + 1 for value in graph[identifier]["inputs"].values() if api_link(value)]
            ranks[identifier] = max(parents, default=0)
        return ranks[identifier]

    ui_nodes = {}
    ui_links = []
    for identifier, node in graph.items():
        definition = schema[node["class_type"]]
        provided = node["inputs"]
        output_ports = [
            {"name": name, "type": kind, "links": [], "slot_index": slot}
            for slot, (name, kind) in enumerate(zip(definition["output_name"], definition["output"], strict=True))
        ]
        column = rank(identifier)
        row = rows[column]
        rows[column] += 1
        ui_nodes[identifier] = {
            "id": int(identifier),
            "type": node["class_type"],
            "pos": [50 + 350 * column, 50 + 285 * row],
            "size": [305, 80],
            "flags": {},
            "order": 0,
            "mode": 0,
            "inputs": [],
            "outputs": output_ports,
            "properties": {"Node name for S&R": node["class_type"]},
            "widgets_values": [],
        }
        if node.get("_meta"):
            ui_nodes[identifier]["title"] = node["_meta"]["title"]

    for identifier, node in graph.items():
        ui_node = ui_nodes[identifier]
        provided = node["inputs"]
        for key, (kind, options, _) in declared[identifier].items():
            widget = isinstance(kind, list) or (kind in WIDGET_TYPES and not options.get("forceInput"))
            if key in provided and api_link(provided[key]):
                parent, source_slot = provided[key]
                output = ui_nodes[parent]["outputs"][source_slot]
                link_id = len(ui_links) + 1
                if kind != output["type"] and kind != "*":
                    raise ValueError(f"{identifier}.{key}: {kind} несумісний з {output['type']}.")
                ui_links.append([link_id, int(parent), source_slot, int(identifier), len(ui_node["inputs"]), kind])
                output["links"].append(link_id)
                ui_node["inputs"].append({"name": key, "type": kind, "link": link_id})
            elif widget and (key in provided or "default" in options):
                value = provided[key] if key in provided else options["default"]
                validate_widget(key, kind, options, value)
                ui_node["widgets_values"].append(value)
                if options.get("control_after_generate"):
                    ui_node["widgets_values"].append("fixed")
                if options.get("image_upload"):
                    ui_node["widgets_values"].append("image")
            elif not widget:
                ui_node["inputs"].append({"name": key, "type": kind, "link": None})
        widget_count = len(ui_node["widgets_values"])
        socket_count = max(len(ui_node["inputs"]), len(ui_node["outputs"]))
        ui_node["size"][1] = max(70, 31 + 24 * widget_count + 19 * socket_count)
        if any(isinstance(value, str) and len(value) > 85 for value in ui_node["widgets_values"]):
            ui_node["size"][1] += 75

    ordered = sorted(ui_nodes.values(), key=lambda item: (ranks[str(item["id"])], item["id"]))
    for order, item in enumerate(ordered):
        item["order"] = order
    return {
        "last_node_id": max(map(int, ui_nodes)),
        "last_link_id": len(ui_links),
        "nodes": ordered,
        "links": ui_links,
        "groups": [],
        "config": {},
        "extra": {"ds": {"scale": 0.75, "offset": [35, 75]}},
        "version": 0.4,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("schema", type=Path, help="JSON із GET /object_info")
    args = parser.parse_args()
    schema = json.loads(args.schema.read_text(encoding="utf-8-sig"))
    graphs = build_graphs()
    ui_graphs = {name: convert(graph, schema) for name, graph in graphs.items()}
    for variant, collection in (("api", graphs), ("ui", ui_graphs)):
        directory = ROOT / "workflows" / variant
        directory.mkdir(parents=True, exist_ok=True)
        for name, graph in collection.items():
            data = json.dumps(graph, ensure_ascii=False, indent=2) + "\n"
            path = directory / f"{name}.json"
            if not path.is_file() or path.read_text(encoding="utf-8") != data:
                path.write_text(data, encoding="utf-8")
    print(f"Перевірено за схемою та збережено {len(graphs)} пар UI/API.")


if __name__ == "__main__":
    main()
