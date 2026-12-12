# Робочі процеси

UI-графи зберігаються у `workflows/ui`, API-графи у `workflows/api`. Для відкриття з диска використайте **Menu → File → Open** і відповідний UI JSON. Вбудовані шаблони `Image Edit (FLUX.2 Klein 4B Distilled)` і `Wan 2.2 5B Video Generation` були джерелом для адаптації графів з локальними вагами, меншими розмірами і явними входами. Тут усі графи використовують штатні вузли ComfyUI. [Документація FLUX.2 Klein](https://docs.comfy.org/tutorials/flux/flux-2-klein) · [Документація Wan 2.2](https://docs.comfy.org/tutorials/video/wan/wan2_2)

| Workflow | Модель | Вхідні вузли API |
| --- | --- | --- |
| `dreamshaper-text-to-image` | DreamShaper 8 | Промпт 2, розмір 4, семплер 5 |
| `image-to-image` | DreamShaper 8 | Промпт 2, зображення 8, денойзинг 5 |
| `flux-text-to-image` | FLUX.2 Klein 4B FP8 | Промпт 4, розмір 5 і 6, seed 7 |
| `image-edit` | FLUX.2 Klein 4B FP8 | Промпт 4, зображення 13 |
| `multi-reference-edit` | FLUX.2 Klein 4B FP8 | Промпт 4, перший референс 13, другий 17 |
| `inpainting` | DreamShaper 8 | Промпт 2, PNG з альфа-каналом 8, ріст маски 4 |
| `outpainting` | DreamShaper 8 | Промпт 2, зображення 8, поля та розтушовування 9 |
| `full-body-character` | FLUX.2 Klein 4B FP8 | Промпт 4, розмір 5 і 6, seed 7 |
| `character-pose` | FLUX.2 Klein 4B FP8 | Промпт 4, зображення персонажа 13 |
| `image-to-video` | Wan 2.2 TI2V 5B | Промпт 4, розмір і кадри 6, зображення 12, FPS 10 |
| `text-to-video` | Wan 2.2 TI2V 5B | Промпт 4, розмір і кадри 6, FPS 10 |
| `upscale` | Lanczos | Зображення 1, коефіцієнт 2 |

## Вхідні зображення і параметри

- Для inpainting використовуйте RGBA PNG. Прозора зона позначає редагування, непрозора копіюється з джерела на фінальне зображення.
- У multi-reference вузли 13 і 17 вже містять демонстраційні референси студії. Для власного завдання виберіть два різні зображення й опишіть, яку деталь треба взяти з кожного.
- Для зміни пози у вузлі 13 за замовчуванням стоїть повнофігурний тестовий робот. Для власного персонажа використовуйте його повнофігурне зображення і явно називайте позу та ознаки дизайну, які слід зберегти.
- Змінюйте ширину і висоту FLUX у вузлах 5 і 6 однаково. Параметри Wan за замовчуванням становлять 512 × 320, 33 кадри, 16 FPS і 20 кроків. Обирайте кратні 32 ширину й висоту і кількість кадрів виду `4n+1`.
- Upscale у цьому графі масштабує зображення штатним Lanczos ×2. Тестові `studio-sample.png` і `studio-mask.png` є в `E:\AI Media Storage\input`.

## Локальне API

```powershell
$python = 'C:\Users\dbrov\AppData\Local\Programs\Python\Python312\python.exe'
$sample = 'E:\AI Media Storage\input\studio-sample.png'
& $python -X utf8 -B -m studio.cli run workflows/api/image-edit.json --image "13=$sample" --prompt 'Change the blue teapot to terracotta orange'
& $python -X utf8 -B -m studio.cli run workflows/api/image-to-video.json --image "12=$sample" --submit-only
& $python -X utf8 -B -m studio.cli queue
& $python -X utf8 -B -m studio.cli wait 'YOUR-PROMPT-ID' --timeout 1200
```

`--set NODE.FIELD=JSON` приймає скалярне JSON-значення. Для тексту вкажіть `--prompt` або JSON-рядок у `--set`. `--log PATH` перед підкомандою пише журнал у вказаний файл. Для повторного локального завантаження того самого результату оберіть нову теку через `--results PATH`. Імпортований клієнт підтримує `status`, `queue`, `upload`, `submit`, `history`, `wait` та `download`. Використовуються локальні маршрути ComfyUI. [Документація HTTP API](https://docs.comfy.org/development/comfyui-server/comms_routes)

## Профілі Wan 2.2

| Профіль | Параметри | Межі перевірки |
| --- | --- | --- |
| Draft | 512 × 320, 25 кадрів, 16 FPS, 16 кроків, штатний VAE | I2V з референсом чайника зберіг форму й базовий колір |
| Standard | 512 × 320, 33 кадри, 16 FPS, 20 кроків, штатний VAE | I2V перевірено. T2V на чайнику має смуги та перенасичення |
| Quality | 640 × 384, 33 кадри, 16 FPS, 20 кроків, просторовий tiled VAE | I2V перевірено на одному референсі |

Спочатку згенеруйте файл через `wan-graph standard image-to-video PATH.json`. Потім виконайте `comfy run PATH.json --image "12=INPUT.png" --submit-only` і збережіть ID. Щоб перевірити тривалу операцію, використайте `comfy wait PROMPT_ID --timeout 660` та звірте `comfy queue` перед повтором. [API-профілі](studio/wan_profiles.json) · [Заміри та кадри](BENCHMARKS.md#друга-фаза)

## Монтажний JSON

Запускайте приклади через `python -X utf8 -B -m studio.production`. Виконуваний файл Python наведено в [INSTALLATION.md](INSTALLATION.md).

| Команда | Що створює |
| --- | --- |
| `render PROJECT.json NEW_OUTPUT_DIR --format landscape` | H.264 MP4, WAV-мікс, SRT, VTT і `render.json` з описом кадрів та кешу |
| `speak REQUEST.json OUTPUT.wav` | WAV, таймінги фраз і SRT/VTT |
| `transcribe INPUT.mp4 PREFIX --language uk` | JSON із таймінгами слів, SRT і VTT |
| `mix MIX.json OUTPUT.wav` | Стерео WAV із монтажем, fades, нормалізацією й приглушенням музики |
| `probe INPUT.mp4` | Технічні відомості з FFprobe |

Формати `landscape`, `portrait` і `square` дають відповідно 1920 × 1080, 1080 × 1920 і 1080 × 1080. Кожна сцена задає тривалість у кадрах і джерело. `camera.from` і `camera.to` приймають `[scale, xPercent, yPercent]`. У `layers` можна додати PNG з прозорістю й окремою глибиною руху. `effects` приймає `mist`, `particles`, `glow`. Для відео `trim_frames` задає відступ від початку. Вхідний звук відеошару подавайте окремою аудіодоріжкою, якщо він потрібний у фінальному міксі.

`transition` задає перекриття з попередньою сценою в кадрах. Для озвучення `rate` керує швидкістю, `delay_ms` задає початковий відступ, а `segments[].pause_ms` додає тишу після фрази. Для змонтованого сценарію титри беруть текст і довжину синтезованих фраз Piper. Ролі `voice`, `music`, `ambience` і `sfx` визначають маршрути FFmpeg. У `audio_roles` задайте `false` для ролі, яку треба прибрати з рендера. Для окремої команди `mix` задайте верхньорівневі `duration_ms` та `audio`.

Відносні шляхи обчислюються від JSON. Для зміни однієї сцени залиште той самий формат і теку проєкту або вкажіть `--cache PATH`. Кеш враховує джерела, параметри сцени, таймінги субтитрів і код рендера. Фінальний монтаж збирається з готових кліпів. [Приклад](production/demo/project.json) · [Схема](production/project.schema.json) · [Походження матеріалів](production/demo/asset-registry.json)

### Music Studio

Префікс команд `python -X utf8 -B -m studio.production music`. Бібліотека зберігається в `music_library`. Змінна `STUDIO_MUSIC_LIBRARY` задає інший локальний каталог. Рушій за замовчуванням — Stable Audio 3 Medium. ACE-Step лишається резервним і використовується для запитів із його специфічними полями або явним `"engine": "ace_step"`. Встановіть Turbo AIO через `tools/Install-StudioModels.ps1 -Family ace-step` й запустіть локальний ComfyUI. Medium запускається своїм Python-воркером із фіксованим локальним кешем Hugging Face. [Встановлений профіль](MODEL_REGISTRY.md#stable-audio-3-medium)

| Команда | Призначення |
| --- | --- |
| `engines` | Перегляд профілів рушіїв і наявності файлів Medium |
| `generate REQUEST.json` | Послідовний синтез чернеток, оригінали, монтажний WAV і метадані |
| `edit REQUEST.json` | Створення варіації, продовження або ремонту за референсом у Medium |
| `import INPUT.wav METADATA.json` | Реєстрація власного файла із зазначеним джерелом і правами |
| `list --project NAME` | Пошук композицій за проєктом |
| `inspect COMPOSITION_ID` | Метадані, дублі й технічні показники |
| `approve COMPOSITION_ID TAKE_ID` | Затвердження прослуханого дубля |
| `archive COMPOSITION_ID` | Архівування композиції зі збереженням файлів |
| `use COMPOSITION_ID --output NEW.wav` | Копія затвердженого WAV. Без `--output` повертає шлях до нього |
| `benchmark REQUEST.json NEW_DIR [--server-pid PID]` | Генерація з часом, VRAM і RAM. `--server-pid` потрібен для ACE-Step. Medium визначає PID воркера автоматично |
| `mix PLAN.json NEW.wav --cache FOLDER` | Музичний мікс без рендера відео |

Запит ACE-Step для `generate` приймає `title`, `project`, `genre`, `description`, `prompt`, `duration` у секундах, `instrumental`, `bpm`, `key_scale`, `time_signature`, `seed`, `inference_steps`, `model` і `alternatives`. Модель `ace-step-1.5-turbo-aio` генерує до 120 секунд за один запит. Значення за замовчуванням становлять 30 с, 120 BPM, `D minor`, розмір `4`, 8 кроків і seed `0`. Альтернативи використовують наступні seed. Зміна seed дає новий запит до моделі. Для вокального запиту `instrumental: false` можна додати `lyrics`. Імпорт приймає назву, проєкт, жанр, опис, `source`, `license` і `rights_confirmed: true`. Python API доступний з `studio.production.music`.

Запит Medium містить `"engine": "stable_audio_3"`, `"model": "medium"`, `prompt`, `duration` від 5 до 120 с, `seed`, `inference_steps: 8` та необов’язкові `alternatives`. Англійський промпт задає інструменти, темп і тональність. Для холодного старту потрібно 10 240 МіБ вільної VRAM, 19 456 МіБ вільної RAM і вільна черга ComfyUI. У бібліотеці зберігаються стерео Float32 Raw 44,1 кГц, Master 48 кГц, Analysis і журнал спроб. [Запит для A](runs/stable-audio-3-benchmark/requests/A-memories.json) · [Бенчмарк](runs/stable-audio-3-benchmark/REPORT.md)

Для `edit` або Python API додайте `method` зі значенням `audio_to_audio`, `continuation` або `inpainting`, шлях `reference`, контрольну суму `reference_sha256` і `rights_confirmed: true`. Варіація приймає `init_noise_level`. Продовження починає маску на межі джерела. Inpainting приймає `mask_start_seconds` і `mask_end_seconds`. Вихід має окремий ID чернетки. Якщо потрібна посемплова фіксація поза маскою, використайте вихідне аудіо навколо змонтованої вставки. [Виміри стиків](runs/stable-audio-3-benchmark/listening.json)

У режимі **Scene Music** додайте `music_prompt` до потрібної сцени й виконайте звичайний `render`. За замовчуванням працює Medium. Поле `music_engine: "ace_step"` вибирає резервний ACE-Step. Модель отримує хронометраж сцени із 12-секундним запасом, тому автоматичний режим підтримує сцени до 108 с. Студія бере безперервний фрагмент, виставляє fade і приглушує музику під диктора. Кеш синтезу й кеш Remotion незалежні.

У **Soundtrack Mode** задайте `soundtrack.clips` у монтажному JSON. Для команди `music mix` передайте ті самі `clips` і `duration_ms` на верхньому рівні. Кліп вказує `file` або `composition_id` затвердженої композиції, а також `start_ms`, `source_start_ms`, `source_end_ms`, `fade_in_ms`, `fade_out_ms` і `gain_db`. Суміжні кліпи з однаковими fade на перекритті утворюють crossfade. `repeat` задає кількість повторень фрагмента, `repeat_crossfade_ms` задає плавний стик. Точки `automation` містять `time_ms` від початку фрагмента і `gain_db`. Навмисні паузи задайте в `silences` як `start_ms` і `end_ms`. Готовий суцільний саундтрек оформіть одним кліпом. Для одного рендера виберіть один режим або звичайні доріжки `audio` з роллю `music`. [Схема](production/project.schema.json) · [Зразки та результати локального тесту](runs/music-studio-ace-step/REPORT.md)

### SFX Studio

Префікс команд `python -X utf8 -B -m studio.production sfx`. Бібліотека зберігається у `sfx_library` всередині налаштованого медіасховища. Для тестів задайте `STUDIO_SFX_LIBRARY` або `sfx --library PATH`. Для Small SFX доступні `cpu` й `cuda`. CPU є стандартним для Small SFX, CUDA — обов’язковим для Medium. Перевіряйте вільну RAM і VRAM перед пакетом. [Встановлення](INSTALLATION.md) · [Реєстр моделей](MODEL_REGISTRY.md#stable-audio-3-small-sfx)

```powershell
python -X utf8 -B -m studio.production sfx engines
python -X utf8 -B -m studio.production sfx generate REQUEST.json
python -X utf8 -B -m studio.production sfx generate-batch BATCH.json
python -X utf8 -B -m studio.production sfx variations REQUEST.json
python -X utf8 -B -m studio.production sfx edit EDIT.json
python -X utf8 -B -m studio.production sfx import IMPORT.json
python -X utf8 -B -m studio.production sfx trim ID
python -X utf8 -B -m studio.production sfx normalize ID --peak-db -2
python -X utf8 -B -m studio.production sfx make-loop ID --crossfade-ms 250
python -X utf8 -B -m studio.production sfx list --status draft
python -X utf8 -B -m studio.production sfx inspect ID
python -X utf8 -B -m studio.production sfx approve ID
python -X utf8 -B -m studio.production sfx archive ID
python -X utf8 -B -m studio.production sfx export EXPORT.json NEW_PACK
python -X utf8 -B -m studio.production sfx benchmark PLAN.json --smoke-only
```

Запит генерації містить `name`, `project`, `category` та англомовний `prompt`. Описуйте джерело, одну дію, дистанцію, характер запису й згасання. Для семплів і коротких ефектів додавайте `TrackType: SFX` до промпту. Передайте `seed` із `variants` або список `seeds`. Для пакета використайте `{"defaults": {...}, "items": [...]}`. Кожен запис має свій ID та SHA-256 Raw/Master. [Підказки Stable Audio](https://github.com/Stability-AI/stable-audio-3/blob/main/docs/guides/prompting.md)

```json
{
  "name": "Розіграш карти",
  "project": "Cursed Dungeon",
  "category": "card_game",
  "prompt": "TrackType: SFX. One playing card snaps flat onto wood. Close dry Foley with a sharp paper slap and a short wooden decay.",
  "model": "small-sfx",
  "device": "cuda",
  "duration": 5,
  "seed": 1729,
  "steps": 8,
  "variants": 3,
  "output_format": "wav",
  "processing": {"trim_silence": true, "attack_pad_ms": 12, "target_peak_db": -2}
}
```

Для атмосфери виберіть `ambience` і довшу тривалість у межах профілю. Для власного циклу використайте `make-loop` на стабільному інтервалі, вказавши межі у мілісекундах. Запис Master зберігається у Float32 WAV. Додатковий `output_format: "ogg"` створює копію для прослуховування. Для зовнішнього імпорту задайте `file`, `sha256`, `license`, `origin` і `rights_confirmed: true` разом із назвою, проєктом і категорією. Команди обробки роблять нові чернетки з посиланням на вихідний запис.

Для Audio Edit задайте `method` як `audio_to_audio`, `continuation` або `inpainting`. Для звуку з бібліотеки передайте `source_id`. Для зовнішнього референсу додайте `reference`, `reference_sha256`, `reference_license`, `reference_origin` і `rights_confirmed: true`. Audio-to-audio використовує `init_noise_level`, inpainting — `mask_start_seconds` і `mask_end_seconds`. Продовження починається на кінці джерела.

Для Sequence згенеруйте кліпи окремо і розмістіть їх у `audio` проєкту або сцени. Для монтажного джерела `sfx_id` використовуйте роль `sfx` чи `ambience`. Поле `duration_ms` задає тривалість одного дубля, `repeat` — кількість відтворень. Fades застосовуються до початку першого й завершення останнього повтору. Для кількох накладених звуків задайте окремі доріжки зі своїми `start_ms` та `gain_db`. Ролі можна вимкнути через `audio_roles`.

Game Audio Export приймає `{"profile":"godot","sample_rate":48000,"assets":[{"basename":"sword_hit","ids":["ID1","ID2"],"spatial":true}]}`. Для коротких звуків використовує PCM16 WAV, для атмосфери — Ogg Vorbis. Для групи за потреби задайте `format`, `loop` і `crossfade_ms`. Застосуйте параметри Loop і Loop Offset з маніфесту на вкладці Import у Godot і прослухайте кілька повторів у Advanced. [Документація Godot](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_audio_samples.html)

Бенчмарк використовує один план для обох моделей. Типовий план Cursed Dungeon зберігається локально в `runs/sfx-studio-benchmark/prompts.json`. У новій копії студії передайте шлях до власного плану або відновіть локальний план. Запустіть команду без `--smoke-only`, щоб після smoke tests перейти до парної матриці. Повторний запуск читає готові записи та перевіряє SHA-256. Результати зберігаються в медіасховищі, звіт і матеріали відбору — у теці контрольного прогону. [Бенчмарк Cursed Dungeon](BENCHMARKS.md#cursed-dungeon-sfx-на-rtx-4070-super)

### Cinematic Animated Stills

Додайте до сцени зі статичною ілюстрацією об’єкт `cinematic`, щоб увімкнути повноекранне кадрування з плавною зміною кольору. Вкажіть `frames`, `camera.from` і `camera.to`. Масштаб `1` покриває кадр, а допустиме зміщення зростає зі збільшенням масштабу. Додатне зміщення рухає зображення праворуч або вниз. `cinematic.interpolation` приймає `sine` та `linear`.

У `cinematic.grade.from` і `cinematic.grade.to` задайте `brightness`, `contrast`, `saturation`, `temperature` та `vignette`. Перші три значення мають нейтральну точку `1`, температура змінюється від `-1` до `1` із нейтральною точкою `0`, віньєтка від `0` до `1`. Пропущені кінцеві значення успадковуються з початкових. `fade_in_frames` і `fade_out_frames` керують затемненням. Для перехресного переходу задайте наступній сцені `transition.type: "fade"` і довжину перекриття у `transition.frames`.

`scenes[].audio` приймає музичні, голосові й шумові доріжки у тому самому форматі, що й `project.audio`. Час локальної доріжки відраховується від початку сцени. У `scenes[].captions` використовуйте `text`, `start_ms` і `end_ms` від початку сцени. Ручні репліки мають пріоритет над субтитрами, згенерованими з `narration`. Для контрольованого розбиття на два рядки задайте переведення рядка як `\n` у JSON. `cinematic.caption_center` зміщує центр підписів у межах 25–75% ширини кадру.

`--without-captions` вимикає підписи у відео та зберігає окремі SRT і VTT. Для самостійного рендера скопіюйте одну сцену до окремого проєкту, змініть її перехід на `{"type": "cut", "frames": 0}` і звірте шляхи відносно нового JSON. Використайте той самий кеш і той самий режим субтитрів, щоб повторно використати відеокліп. [Редагований пролог](production/cursed-dungeon-prologue/project.json) · [Самостійні сцени](production/cursed-dungeon-prologue/scenes) · [Звіт](production/cursed-dungeon-prologue/REPORT.md)

### Voice Studio

`python -X utf8 -B -m studio.production voice engines` показує локальні моделі, голоси і підтримку наголосів, seed та референсів. `voice synthesize REQUEST.json` записує WAV і JSON таймінгів поряд із ним. Запит завжди містить вихідний сценарний `text`, а файли та вихідний шлях обчислюються від теки запиту. Попередня команда `speak` підтримує свої запити Piper.

```json
{
  "engine": "holos",
  "model": "onnx-int8",
  "voice": "male-baritone-mature-warm",
  "language": "uk",
  "speed": 1.0,
  "text": "Але прийшла біда. Навіть у глибині лісів запанувала тиша.",
  "pauses": {"sentence_ms": 450, "after_ms": {"1": 1020}},
  "pronunciation_dictionary": {
    "exceptions": {"біда": "біда́", "тиша": "ти́ша"},
    "proper_names": {},
    "world_terms": {"Прокляті Підземелля": "Прокля́ті Підземе́лля"}
  },
  "output_path": "audio/test-take.wav"
}
```

Словник можна вказати окремим JSON. Явний наголос U+0301 у тексті має пріоритет. HolosTTS отримує IPA після підготовки тексту, а Piper приймає слова зі словника та використовує власну модель наголосу. Підказки для інших мов, чисел і незнайомих термінів можна задати як заміни у словнику. `seed` і `reference_audio` проходять перевірку можливостей двигуна. Референс потребує шляху й підтвердження прав, а інстальовані Piper і Holos ONNX наразі використовують зареєстровані голоси. [Порівняння голосів](runs/voice-quality-comparison/REPORT.md)

Пролог Cursed Dungeon v0.2 використовує затверджений чоловічий бас HolosTTS. Його запити синтезу, наголоси й новий монтаж збережені поряд із попередньою версією. [Параметри прологу v0.2](production/cursed-dungeon-prologue/v0.2/REPORT.md)

### Qwen3-TTS

Ізольований Python 3.12.10 із `qwen-tts 0.1.1`, `torch/torchaudio 2.10.0+cu128`, BF16 і SDPA перевірено на RTX 4070 SUPER. Ваги обох моделей займають разом 9,06 ГБ. Перший інсталятор використовує Python 3.12, `uv`, `curl.exe` та публічні сховища, після цього воркер читає ваги локально. `-VerifyOnly` перевіряє SHA-256 і CUDA. [Інсталятор](production/voice/install_qwen3.ps1) · [Залежності](production/voice/qwen3-tts.lock.txt) · [Ваги](production/voice/qwen3-models.json)

```powershell
$voicePython = '.\production\voice\.qwen3-tts\Scripts\python.exe'
& $voicePython -X utf8 -B -m studio.production voice list
& $voicePython -X utf8 -B -m studio.production voice inspect cursed_dungeon_narrator_a_v1
```

Для `voice design design.json` збережіть короткий текст та опис голосу. Ключ `profile` створює чернетку в `voice_library/<project>/<slug>/vN`. Перед повторним використанням перевірте, що сказаний текст збігається з `reference.txt`.

```json
{
  "engine": "qwen3_tts",
  "mode": "voice_design",
  "language": "English",
  "instruct": "A mature male narrator with a warm baritone and a measured, reflective delivery.",
  "text": "In a distant kingdom, there once was a golden age.",
  "output_dir": "design-take-01",
  "seed": 1882,
  "profile": {"project": "cursed_dungeon", "slug": "narrator_en", "version": 1, "name": "Narrator EN"}
}
```

Для готового профілю використайте `voice generate line.json` або `voice synthesize line.json`. Для `generate-batch` замініть `text` масивом `items` з парами `id` і `text`. Кожен `id` формує основне ім’я WAV, SRT і VTT. `benchmark` запускає той самий синтез без кешу.

```json
{
  "engine": "qwen3_tts",
  "mode": "voice_clone",
  "language": "English",
  "voice_id": "cursed_dungeon_narrator_a_v1",
  "evaluation": true,
  "text": "But then came disaster.",
  "seed": 822,
  "output_dir": "line-take-01",
  "pause_ms": 300,
  "batch_size": 2,
  "timeout_s": 900
}
```

`evaluation: true` дозволяє погоджені проби синтетичних чернеток. Після художнього затвердження виконайте `voice set-status ID approved`. Для зовнішнього референсу `voice clone REQUEST.json` потребує `profile`, локального WAV у `reference_audio`, точного `reference_text`, `rights`, `rights_confirmed: true` і мови. Профіль реєструється як `draft`. Для заміни референсу створюйте наступну версію.

Особливості вимови задайте в `pronunciation_dictionary` через текстові заміни або шлях до JSON. `result.json` зберігає оригінал, підготовлені фрази, таймінги, гучність і вимірювання. `*.raw.wav` має рідні 24 кГц, Master типово використовує 48 кГц і статичне вирівнювання до −23 LUFS з обмеженням піку. У `postprocess` можна змінити або вимкнути `sample_rate`, `target_lufs`, `peak_dbtp`, а також задати `highpass_hz`, `compress`, `fade_ms`, `trim_start_ms` і `trim_end_ms`. Base приймає параметри генерації, опубліковані у Qwen, і працює без інструкцій керування темпом або інтонацією. Seed фіксує стан генератора для даної конфігурації. [API Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS)

Для Python імпортуйте `studio.production.qwen.service`. Функції `design(request)`, `clone(request, base=...)` і `generate(request)` приймають словники. `generate(request, force=True)` обходить кеш. Синтез повертає довжину, шляхи і метрики. Вихідна тека має бути новою, а шляхи у `takes` відносні до `output_dir`.

```powershell
& $voicePython -X utf8 -B -m studio.production voice fit-scene project.json scene_01 line-take-01/result.json project.en.json
& $voicePython -X utf8 -B -m studio.production render project.en.json render-en --cache scene-cache
```

`fit-scene` підставляє Master, відновлює субтитри й підганяє кадри за тривалістю аудіо, іншими доріжками та переходами. Для пакетного результату виберіть репліку через `--take ID`. Рендер повної версії прологу потребує прийнятого голосу та перекладу. [Перевірка сцени й кешу](runs/qwen3-tts-comparison/montage/english/render.json)

### Повний пролог Cursed Dungeon EN/UK

Англомовний монтаж v2.2 містить 12 сцен, окремі майстри диктора і субтитри, зіставлені з українським сценарієм за ID реплік. У `project.json` задано камеру, кольорокорекцію, переходи й розташування доріжок. Самостійні JSON у `scenes` можна рендерити стандартною командою `studio.production render` із чинним кешем. [Проєкт](production/cursed-dungeon-prologue-en/project.json) · [Сцени](production/cursed-dungeon-prologue-en/scenes) · [Звіт](production/cursed-dungeon-prologue-en/REPORT.md)

Для повторного експорту з підготовлених WAV і кешу виконайте `renders/export.py` з кореня студії через локальний Python із Pillow. Перший MP4 отримує AAC із фінального WAV. Другий додає українські субтитри й копіює той самий аудіопотік. Наявні файли експорту зберігаються під час повторного запуску. [Скрипт експорту](production/cursed-dungeon-prologue-en/renders/export.py) · [Мікс і незалежні доріжки](production/cursed-dungeon-prologue-en/audio)
