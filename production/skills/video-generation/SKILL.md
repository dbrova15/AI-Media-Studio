---
name: video-generation
description: Генерує коротке відео локальним Wan 2.2 з тексту або стартового кадру.
---

# Генерує коротке відео локальним Wan 2.2 з тексту або стартового кадру

Працюй у корені AI Media Studio. Прочитай `AGENTS.md` і відповідний розділ `WORKFLOWS.md`.

Запускай команди через `python -X utf8 -B -m studio.production`. Використай локальний шлях Python з `INSTALLATION.md`, якщо команда `python` відсутня в PATH.

Використовуй Standard із `workflows/api/image-to-video.json` або `text-to-video.json`. Для I2V передай `--image '12=PATH'`. Переглянь `BENCHMARKS.md`, звір VRAM і чергу, збережи ID та візуально перевір готовий MP4.

Для ComfyUI додай `comfy` перед `status`, `queue`, `run` або `wait`. Після тайм-ауту перевір чергу та історію за ID.
Використовуй наявні моделі й локальні джерела. Записуй результати в новий шлях і перевіряй їх перед звітом.
