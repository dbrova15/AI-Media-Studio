---
name: game-audio-export
description: Готує Godot-пакети локальних SFX з PCM16 WAV, Ogg Vorbis, варіаціями й JSON-маніфестом.
---

# game-audio-export

1. Працюй у корені AI Media Studio. Знайди потрібні ID через `sfx list` і `sfx inspect`. Вкажи `profile: godot` та `sample_rate: 48000` або `44100`.
2. Для кожної групи задай `basename`, список `ids` і `spatial`. Для просторових коротких ефектів вибирай mono, для UI або непросторових ефектів за потреби stereo. Для довгого тла використовуй Ogg Vorbis.
3. Запусти `python -X utf8 -B -m studio.production sfx export EXPORT.json NEW_PACK`. Перевір усі файли, контрольні суми, категорії, варіації й статуси у `manifest.json`.
4. У Godot перевір Import і Advanced. Для OGG застосуй Loop та Loop Offset з маніфесту. Для варіативних ефектів можна використати AudioStreamRandomizer. Тестові імпорти роби в окремому проєкті.
