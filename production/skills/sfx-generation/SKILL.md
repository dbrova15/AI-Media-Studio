---
name: sfx-generation
description: Генерує локальні one-shot, варіації, атмосфери й Audio Edit через Stable Audio 3 Small SFX або Medium. Використовуй для звукових ефектів, пакетів і порівняння моделей.
---

# sfx-generation

1. Працюй у корені AI Media Studio. Прочитай AGENTS.md, розділ SFX Studio у WORKFLOWS.md і профіль у MODEL_REGISTRY.md.
2. Виконай `python -X utf8 -B -m studio.production sfx engines`. Звір режими, ревізії, чергу ComfyUI та вільну RAM/VRAM. Для коротких SFX почни зі Small SFX. Коли CUDA вільна, вибирай її для пакета. Medium запускай на CUDA за чинним профілем.
3. Підготуй JSON із `name`, `project`, `category`, англомовним `prompt`, `duration`, `model`, `device`, `steps` i `seed`. Запусти `sfx generate REQUEST.json`. Для варіацій вкажи `seeds` або `seed` з `variants`. Для пакета використай `sfx generate-batch BATCH.json` із `defaults` і `items`.
4. Для редагування вкажи `method` і `source_id` або підтверджені права, SHA-256, походження і ліцензію зовнішнього референсу. Перевір допустимість меж маски.
5. Зберігай Raw, Master, метрики та фактичний seed. Для порівняння використовуй однакові промпти, тривалості й seed, фіксуй холодний і повторний запуск.
