# Реєстр моделей

## Stable Audio 3 Medium

Офіційні post-trained ваги Medium та T5Gemma використовуються в одному HF snapshot `d4d3579395a8ac0df4ab13b5b1d7138ce7290f81`. Розмір головного checkpoint із вбудованим SAME-L — 9 222 116 660 байтів. У реєстрі ізольованого runtime є розміри й SHA-256 усіх дев’яти файлів, ревізія коду, lockfile та CUDA-профіль. Runtime — `D:\AI\stable-audio-3`, кеш — під `cache/stable-audio-3` у сховищі студії. Ваги мають умови Stable Audio Community License, T5Gemma також має умови Gemma, код — MIT. Питання комерційного випуску погоджується окремо. [Маніфест SHA-256](production/music/stable_audio_3/snapshot.json) · [Профіль](production/music/stable_audio_3/profile.json) · [Умови й джерела](runs/stable-audio-3-benchmark/LICENSES.md)

## Stable Audio 3 Small SFX

Post-trained `stabilityai/stable-audio-3-small-sfx` працює в наявному runtime Stable Audio 3. Ревізія — `05ca3857881c94a2b84026b1111c537d78f5f9f0`. Checkpoint має 2 270 384 940 байтів і SHA-256 `ed9cf1b6172f1a8c2921a9560c21109ff3239524563ced9dce6dcdef41e2f515`. У кеші перевірено всі 12 файлів. Сім ідентичних файлів T5Gemma повторно використано через жорсткі посилання на тому самому томі. Діють Stable Audio Community License і Gemma Terms of Use. Перелік ліцензійних джерел зберігається локально в `runs/sfx-studio-benchmark/LICENSES.md`. [SHA-256 артефактів](production/sfx/small-sfx.snapshot.json) · [Картка моделі](https://huggingface.co/stabilityai/stable-audio-3-small-sfx)

## ACE-Step 1.5 Turbo AIO

Встановлено один checkpoint `checkpoints/ace_step_1.5_turbo_aio.safetensors` у каталозі моделей ComfyUI. Інсталятор звірив розмір 10 025 478 736 байтів та SHA-256 `67b0f43aa5c51c840bd0228e6a935d8ff416ec87e5df2fc0637da17a561252bc`. Comfy-Org позначає пакування як Apache-2.0, а авторська публікація ACE-Step має позначку MIT. [Маніфест студії](studio/models.json) · [Ревізія Comfy-Org](https://huggingface.co/Comfy-Org/ACE-Step-1.5/blob/d84f74778c9389dba94211b51ee4354f7a9e6300/checkpoints/ace_step_1.5_turbo_aio.safetensors) · [Авторська публікація](https://huggingface.co/ACE-Music/Ace-Step1.5)

## Qwen3-TTS

Ваги зберігаються в `production/voice/models/qwen3-tts`. Маніфест студії та маніфест інсталятора фіксують розмір і SHA-256. Моделі працюють через окремий Python у `production/voice/.qwen3-tts`. [Реєстр студії](studio/models.json) · [Ваги й ревізії](production/voice/qwen3-models.json)

| Модель | Ревізія | Байти | Ліцензія |
| --- | --- | ---: | --- |
| VoiceDesign | `5ecdb67327fd37bb2e042aab12ff7391903235d3` | 4 520 162 313 | Apache-2.0. [Картка Qwen](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign/tree/5ecdb67327fd37bb2e042aab12ff7391903235d3) |
| Base | `fd4b254389122332181a7c3db7f27e918eec64e3` | 4 544 228 181 | Apache-2.0. [Картка Qwen](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base/tree/fd4b254389122332181a7c3db7f27e918eec64e3) |

Три англомовні голоси Cursed Dungeon мають синтетичні референси. Для зовнішнього WAV потрібен окремий дозвіл на синтетичне відтворення і перевірка дозволеного способу публікації. [Права та джерела](runs/qwen3-tts-comparison/LICENSES.md)

## Наявні компоненти до розгортання

| Компонент | Шлях | Стан і ліцензія |
| --- | --- | --- |
| DreamShaper 8, SD 1.5 | `D:\AI\stable-diffusion-webui\models\Stable-diffusion\dreamshaper_8.safetensors` | 2 132 625 894 байти. CreativeML Open RAIL-M. Тестований у двох середовищах. [Картка автора](https://huggingface.co/Lykon/dreamshaper-8) |
| Швидкий VAE preview AUTOMATIC1111 | `D:\AI\stable-diffusion-webui\models\VAE-approx\model.pt` | 213 777 байтів. Компонент попереднього перегляду наявного WebUI |

Початковий аудит не виявив окремих ваг LoRA, VAE, ControlNet чи embeddings у `D:\AI`. Каталог `D:\AI\DreamShaper` під час поточного аудиту був порожній. Наявний DreamShaper підключено через YAML, без повторного завантаження.

Офіційна portable-збірка додала шість малих файлів `vae_approx` у своєму каталозі моделей, пари `taesd_encoder/decoder`, `taesdxl_encoder/decoder` та `taef1_encoder/decoder` по 2,45–2,46 МБ на файл. Це моделі попереднього перегляду від проєкту TAESD (MIT). [TAESD](https://github.com/madebyollin/taesd)

## Файли для FLUX та Wan

Шляхи нижче відносні до `D:\AI\ComfyUI_windows_portable\ComfyUI\models`. Усі шість файлів встановлено. Розміри та SHA-256 збіглися з [studio/models.json](studio/models.json), а ComfyUI показав кожен файл у відповідній категорії через `/models`. Джерела позначають ці файли ліцензією Apache-2.0.

| Група | Шлях | Розмір, ГБ | Джерело |
| --- | --- | ---: | --- |
| FLUX | `diffusion_models/flux-2-klein-4b-fp8.safetensors` | 4,071 | [Black Forest Labs FP8](https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8) |
| FLUX | `text_encoders/qwen_3_4b.safetensors` | 8,045 | [Comfy-Org Klein 4B](https://huggingface.co/Comfy-Org/Flux-2-Klein-4B) |
| FLUX | `vae/flux2-vae.safetensors` | 0,336 | [Comfy-Org Klein 4B](https://huggingface.co/Comfy-Org/Flux-2-Klein-4B) |
| Wan | `diffusion_models/wan2.2_ti2v_5B_fp16.safetensors` | 10,000 | [Оригінал Wan-AI](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B) · [Пакування Comfy-Org](https://huggingface.co/Comfy-Org/Wan-2.2) |
| Wan | `text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors` | 6,736 | [Google UMT5](https://huggingface.co/google/umt5-xxl) · [Пакування Comfy-Org](https://huggingface.co/Comfy-Org/Wan-2.2) |
| Wan | `vae/wan2.2_vae.safetensors` | 1,409 | [Пакування Comfy-Org](https://huggingface.co/Comfy-Org/Wan-2.2) |

Разом 30,597 ГБ, або приблизно 28,50 ГіБ. ComfyUI 0.47.0 сумісний із потрібними вузлами. Для Wan інструкція ComfyUI описує підтримку через offload на споживчих GPU. Реальний бюджет VRAM залежить від роздільності, кількості кадрів і фонових процесів. [FLUX.2 Klein у ComfyUI](https://docs.comfy.org/tutorials/flux/flux-2-klein) · [Wan 2.2 у ComfyUI](https://docs.comfy.org/tutorials/video/wan/wan2_2)

## Голоси й розпізнавання

Шляхи відносні до `production/voice/models`. Голоси перевірено за встановленими картками моделей і документацією видавця щодо комерційного застосування. Для Lada вказуйте джерело при поширенні ваг або матеріалів датасету згідно з Apache-2.0. [Комерційне використання Piper](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md)

| ID | Мова | Файли | Ліцензія записів за карткою |
| --- | --- | --- | --- |
| `lada` | українська | `piper/lada/uk_UA-lada-medium.onnx` і `.onnx.json` | Apache-2.0 |
| `ukrainian` | українська, 3 голоси | `piper/ukrainian/uk_UA-ukrainian_tts-medium.onnx` і `.onnx.json` | CC0-1.0 |
| `kristin` | англійська | `piper/kristin/en_US-kristin-medium.onnx` і `.onnx.json` | Public domain, LibriVox |
| `norman` | англійська | `piper/norman/en_US-norman-medium.onnx` і `.onnx.json` | Public domain, LibriVox |
| Faster-Whisper base | багатомовна модель розпізнавання | `whisper-base/model.bin` та конфігурація | MIT за карткою моделі |

Piper поширюється під GPL-3.0. Голоси отримано з ревізії `7e394cbe8861b97c4b4bccbae60f2ce57dcd916f`, Faster-Whisper base — з `ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66`. [Код Piper](https://github.com/OHF-Voice/piper1-gpl) · [Картки голосів](https://huggingface.co/rhasspy/piper-voices/tree/7e394cbe8861b97c4b4bccbae60f2ce57dcd916f) · [Модель розпізнавання](https://huggingface.co/Systran/faster-whisper-base/tree/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66)

| Пакет Voice Studio | Джерело прав та стан |
| --- | --- |
| HolosTTS ONNX INT8 | Ваги MIT. Три локальні графи перевірено за SHA-256. [Картка](https://huggingface.co/patriotyk/HolosTTS#license) · [Контрольні суми](runs/voice-quality-comparison/local/holos-model-hashes.json) |
| HolosTTS CC0 voices | Окремий банк ембеддінгів із Common Voice 27.0 під CC0 1.0. Походження та SHA-256 звірено з маніфестом. [Опис голосів](https://huggingface.co/datasets/Morkon/holos-voices-uk-cc0#походження-та-ліцензія) |
| Mova-TTS Q8_0 | Відкриті ваги Apache-2.0 та голоси з OpenTTS. Декодер NeuCodec потребує прийняття умов доступу. [Картка моделі](https://huggingface.co/Mikhailo/mova-tts) · [Декодер](https://huggingface.co/neuphonic/neucodec-onnx-decoder) |
| StyleTTS2 Ukrainian | Резервні ваги MIT. Автор окремо застерігає щодо прав на голоси з демо. [Картка моделі](https://huggingface.co/patriotyk/styletts2_ukrainian_single) · [Пояснення автора](https://huggingface.co/spaces/patriotyk/styletts2-ukrainian/discussions/11) |
