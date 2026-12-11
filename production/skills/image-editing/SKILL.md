---
name: image-editing
description: Редагує локальні зображення через FLUX, inpainting, outpainting і зміну пози.
---

# Редагує локальні зображення через FLUX, inpainting, outpainting і зміну пози

Працюй у корені AI Media Studio. Прочитай `AGENTS.md` і відповідний розділ `WORKFLOWS.md`.

Запускай команди через `python -X utf8 -B -m studio.production`. Використай локальний шлях Python з `INSTALLATION.md`, якщо команда `python` відсутня в PATH.

Вибери граф і номери входів із `WORKFLOWS.md`. Для однієї ілюстрації використовуй `workflows/api/image-edit.json` та `--image '13=PATH'`. Перед редагуванням перевір дозволеність референсу і збережи вхідний арт.

Для ComfyUI додай `comfy` перед `status`, `queue`, `run` або `wait`. Після тайм-ауту перевір чергу та історію за ID.
Використовуй наявні моделі й локальні джерела. Записуй результати в новий шлях і перевіряй їх перед звітом.
