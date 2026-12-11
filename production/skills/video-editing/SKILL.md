---
name: video-editing
description: Монтує локальні зображення і відеофайли через JSON, Remotion та FFmpeg.
---

# Монтує локальні зображення і відеофайли через JSON, Remotion та FFmpeg

Працюй у корені AI Media Studio. Прочитай `AGENTS.md` і відповідний розділ `WORKFLOWS.md`.

Запускай команди через `python -X utf8 -B -m studio.production`. Використай локальний шлях Python з `INSTALLATION.md`, якщо команда `python` відсутня в PATH.

Налаштуй сцени за `production/project.schema.json` і прикладом `production/demo/project.json`. Збережи сусідні сцени і формат, щоб повторно використати їхній кеш. Запусти `render PROJECT.json NEW_OUTPUT_DIR`, потім перевір `render.json`.

Використовуй наявні моделі й локальні джерела. Записуй результати в новий шлях і перевіряй їх перед звітом.
