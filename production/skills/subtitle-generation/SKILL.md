---
name: subtitle-generation
description: Готує локальні субтитри та таймінги слів через Faster-Whisper.
---

# Готує локальні субтитри та таймінги слів через Faster-Whisper

Працюй у корені AI Media Studio. Прочитай `AGENTS.md` і відповідний розділ `WORKFLOWS.md`.

Запускай команди через `python -X utf8 -B -m studio.production`. Використай локальний шлях Python з `INSTALLATION.md`, якщо команда `python` відсутня в PATH.

Запусти `transcribe AUDIO VIDEO_CAPTIONS --language uk` або `--language en`. Перевір текст, власні назви і таймінги в JSON, після чого використай SRT або VTT. Для відомого сценарію бери точні таймінги з Piper.

Використовуй наявні моделі й локальні джерела. Записуй результати в новий шлях і перевіряй їх перед звітом.
