---
name: audio-editing
description: Монтує та зводить локальні аудіодоріжки через FFmpeg.
---

# Монтує та зводить локальні аудіодоріжки через FFmpeg

Працюй у корені AI Media Studio. Прочитай `AGENTS.md` і відповідний розділ `WORKFLOWS.md`.

Запускай команди через `python -X utf8 -B -m studio.production`. Використай локальний шлях Python з `INSTALLATION.md`, якщо команда `python` відсутня в PATH.

Підготуй JSON з `duration_ms` і масивом `audio`. Ролі `voice`, `music` та `sfx` визначають зведення та приглушення музики. Вкажи `start_ms`, `source_ms`, `duration_ms`, `gain_db` і fades за потреби. Запусти `mix MIX.json OUTPUT.wav`.

Для музичних чернеток використовуй `music engines`, `music generate REQUEST.json` і `music edit REQUEST.json`. Medium вибирається через `engine: "stable_audio_3"`. В англійському промпті вкажи інструмент, настрій, потрібний темп і структуру. Зберігай окремі Raw, Master й Analysis та seed для кожної альтернативи. Для варіації, продовження чи inpainting звір SHA-256 і права на референс. У вимірах розрізняй незмінний Raw і підготовлену копію для прослуховування. [Параметри Music Studio](../../../WORKFLOWS.md#music-studio)

Використовуй наявні моделі й локальні джерела. Записуй результати в новий шлях і перевіряй їх перед звітом.
