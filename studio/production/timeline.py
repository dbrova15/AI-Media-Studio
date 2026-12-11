"""Валідація сцен і спільна шкала кадрів."""

import re


FORMATS = {"landscape": (1920, 1080), "portrait": (1080, 1920), "square": (1080, 1080)}
TRANSITIONS = {"cut", "fade", "dissolve", "wipeleft", "wiperight"}


def timeline(project, format_override=None):
    if project["schema_version"] != 1:
        raise ValueError("Підтримується JSON версії 1")
    format_name = format_override or project["format"]
    width, height = FORMATS[format_name]
    fps = project.get("fps", 24)
    scenes = project["scenes"]
    if type(fps) is not int or not 1 <= fps <= 60 or not scenes:
        raise ValueError("Потрібна принаймні одна сцена та цілий FPS від 1 до 60")
    position = 0
    spans = []
    ids = set()
    for index, scene in enumerate(scenes):
        name = scene["id"]
        length = scene["frames"]
        if name in ids or not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            raise ValueError(f"Недопустимий або повторний ID сцени: {name}")
        ids.add(name)
        if type(length) is not int or length <= 0:
            raise ValueError(f"{name}: потрібна додатна ціла кількість кадрів")
        transition = scene.get("transition", {"type": "cut", "frames": 0})
        style, overlap = transition["type"], transition["frames"]
        if (style not in TRANSITIONS or type(overlap) is not int or
                not 0 <= overlap < length or (style == "cut") != (overlap == 0)):
            raise ValueError(f"{name}: некоректний перехід")
        if overlap and (index == 0 or overlap >= scenes[index - 1]["frames"] - spans[-1]["overlap"]):
            raise ValueError(f"{name}: перехід перевищує доступні кадри попередньої сцени")
        position -= overlap
        spans.append({"id": name, "start": position, "end": position + length,
                      "overlap": overlap, "transition": style})
        position += length
    return format_name, width, height, fps, spans


def milliseconds(frames, fps):
    return round(frames * 1000 / fps)
