---
name: image-generation
description: Створює нові локальні зображення із тексту через DreamShaper 8 або FLUX.2 Klein.
---

# Створює нові локальні зображення із тексту через DreamShaper 8 або FLUX.2 Klein

Працюй у корені AI Media Studio. Прочитай `AGENTS.md` і відповідний розділ `WORKFLOWS.md`.

Запускай команди через `python -X utf8 -B -m studio.production`. Використай локальний шлях Python з `INSTALLATION.md`, якщо команда `python` відсутня в PATH.

Для нового зображення почни з `workflows/api/dreamshaper-text-to-image.json` або `workflows/api/flux-text-to-image.json`. Повнофігурного персонажа генеруй із `workflows/api/full-body-character.json`. Передай текст через `--prompt` і збережи `prompt_id`.

Для ComfyUI додай `comfy` перед `status`, `queue`, `run` або `wait`. Після тайм-ауту перевір чергу та історію за ID.
Використовуй наявні моделі й локальні джерела. Записуй результати в новий шлях і перевіряй їх перед звітом.
