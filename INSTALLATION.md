# Встановлення та запуск

## Розгортання з копії Git

Для перевіреного профілю потрібна 64-бітна Windows 11 із сучасним драйвером NVIDIA. Відкрийте PowerShell 7 у корені проєкту. Для модулів `Voice` і `StableAudio` потрібен `uv` у `PATH`. Для відео потрібні Node.js 22 або новіший із `npm`, а також `ffmpeg.exe` з `libopenh264` та `ffprobe.exe`. Перевірено Node.js 24.21.0, npm 11.19.0 і FFmpeg 7.1.1 зі збірки Krita. FFmpeg можна підключити через `PATH` або змінні `STUDIO_FFMPEG` і `STUDIO_FFPROBE`. Скрипт використовує системні `curl.exe` і `tar.exe`. Доступний простір має вмістити понад 60 ГБ самих ваг для повного профілю, а також runtime, браузер, пакети, кеш і майбутні результати.

```powershell
# Переглянути, що розгорнеться і де
.\Deploy-Studio.ps1 -Plan

# Розгорнути ComfyUI, графи та моделі для зображень, відео і резервного ACE-Step
.\Deploy-Studio.ps1 -Component Comfy -RuntimeRoot 'D:\AI Studio Runtime' -StorageRoot 'E:\AI Media Storage'

# Додати монтаж, Piper, Faster-Whisper, Qwen3-TTS і HolosTTS
.\Deploy-Studio.ps1 -Component Video,Voice

# Встановити всі компоненти, включно зі Stable Audio 3 Medium
.\Deploy-Studio.ps1
```

Для першого завантаження Stable Audio 3 Medium відкрийте картку моделі, отримайте доступ і ввійдіть через `uvx --from huggingface-hub==1.33.0 hf auth login`. Ваги та артефакти беруться із зафіксованої ревізії. За наявності повного перевіреного кешу цей крок авторизації можна пропустити. [Stable Audio 3 Medium](https://huggingface.co/stabilityai/stable-audio-3-medium)

Для SFX Studio встановіть post-trained Small SFX поверх чинного runtime Stable Audio. Отримайте доступ до моделі на Hugging Face. З кореня студії виконайте команду нижче. Вона перевіряє розмір і SHA-256 файлів і повторно використовує вміст кешу Medium, коли артефакти збігаються. Наявне Python-середовище підтримує PCM16 і Ogg Vorbis через `soundfile`. [Small SFX](https://huggingface.co/stabilityai/stable-audio-3-small-sfx)

```powershell
& 'D:/AI/stable-audio-3/.venv/Scripts/python.exe' -X utf8 -B -m production.sfx.install_small_sfx
python -X utf8 -B -m studio.production sfx engines
```

На новій копії типовими є сусідні `AI Media Studio Runtime` і `AI Media Storage`. Явно задані шляхи записуються в ігноровані Git файли `studio/comfy-root.txt` і `studio/storage-root.txt`. Для вже розгорнутої копії повторіть команду без параметрів шляхів. На чинній інсталяції буде використано наявний `D:\AI\ComfyUI_windows_portable` і задане сховище. Щоб використати локальний офіційний архів ComfyUI, передайте `-ComfyArchive 'D:\архіви\ComfyUI_windows_portable_nvidia.7z'`. Після обриву завантаження повторіть ту саму команду.

Скрипт із чистої копії підключає теки `media`, `runs`, `voice_library`, `music_library` і `production/voice/models` до відповідних тек у `studio-local` під коренем даних. Наявні теки використовуються на місці. Готові рендери, вхідні ілюстрації, монтажні проєкти, голосові профілі й музичну бібліотеку відновлюйте з окремої приватної копії. Для перенесення чинної студії зберігайте активне сховище, локальні `media`, `runs`, бібліотеки та потрібні `production/cursed-dungeon*` і `production/demo/assets`. Звіти й посилання на історичні експорти в документації доступні після відновлення відповідних тек. Тестові Mova-TTS і StyleTTS2 були окремими експериментами. DreamShaper працює напряму в ComfyUI, тож окреме встановлення редактора AUTOMATIC1111 для нової студії зайве.

Після встановлення відкрийте `Start-Studio.cmd`, а для командного рядка з тими самими шляхами кешу й рушіїв скористайтеся `Start-Studio.cmd --shell`. У відкритій консолі виконайте `pwsh` для переходу в PowerShell. Для CLI використовуйте системний Python 3.12 або шлях, який поверне `uv python find 3.12.10` після встановлення модуля `Voice`.

```powershell
.\Deploy-Studio.ps1 -VerifyModels
python -X utf8 -B -m studio.cli status
python -X utf8 -B -m studio.cli queue
python -X utf8 -B -m studio.production voice engines
python -X utf8 -B -m studio.production music engines
```

`-VerifyModels` звіряє розмір і SHA-256 DreamShaper, FLUX, Wan та ACE-Step без завантаження або запису. Для перевірки генерації запустіть `dreamshaper-text-to-image` або `flux-text-to-image`, а для монтажу відкрийте [демопроєкт](production/demo/project.json) після відновлення його ілюстрацій. [Робочі процеси](WORKFLOWS.md)

## Середовище

| Компонент | Перевірена версія або шлях |
| --- | --- |
| Windows | Windows 11 Home, збірка 26300 |
| GPU | NVIDIA GeForce RTX 4070 SUPER, 12 282 МіБ VRAM за NVIDIA-SMI |
| Драйвер NVIDIA | 621.24, NVIDIA-SMI повідомляє CUDA UMD 13.5 |
| CPU / RAM | AMD Ryzen 5 7500F, 6 ядер / 12 потоків. Два модулі по 16 ГіБ, налаштовано 5200 МТ/с. Windows бачить близько 31,7 ГіБ фізичної RAM |
| ComfyUI | 0.47.0 NVIDIA portable, `D:\AI\ComfyUI_windows_portable`, GPL-3.0 |
| Portable runtime | Python 3.13.14, PyTorch 2.14.1+cu130, frontend 1.59.15, workflow templates 0.11.123 |
| Python для клієнта | 3.12.10, `C:\Users\dbrov\AppData\Local\Programs\Python\Python312\python.exe` |
| AUTOMATIC1111 | 1.10.1, AGPL-3.0, Python 3.10.6, PyTorch 2.1.2+cu121, Gradio 3.41.2 |
| Git | 2.49.0.windows.1, `C:\Program Files\Git\cmd\git.exe` |
| FFmpeg / FFprobe | 7.1.1, LGPL-2.1-or-later за `ffmpeg -L`, `C:\Program Files\Krita (x64)\bin`. Для збереження відео штатний ComfyUI використовує PyAV 19.0.2, BSD-3-Clause |

Вихідний вільний простір становив 10,86 ГіБ на `C:`, 185,21 ГіБ на `D:` і 260,82 ГіБ на `E:`. Архів і нові ваги розміщено на `D:`. Після встановлення моделей на цьому диску залишилося 150,29 ГіБ.

## Відтворення встановлення

1. Використайте офіційний `ComfyUI_windows_portable_nvidia.7z` для v0.47.0. Розмір 2 107 960 067 байтів, SHA-256 `8ab3f3f22161689436befe60fcc127a306577ab4eec3b524d0ef6ecd1aed8153`. Вихідний архів студії збережено у `downloads`. [Офіційний реліз](https://github.com/Comfy-Org/ComfyUI/releases/tag/v0.47.0)
2. Розпакуйте архів у нову теку під `D:\AI`, щоб `D:\AI\ComfyUI_windows_portable\python_embeded\python.exe` існував. Збірка використовує власний Python.
3. Для завантаження і перевірки ваг запустіть `.\tools\Install-StudioModels.ps1 -Family all`. Якщо Windows DNS працює, а curl повертає помилку резолвінгу, використайте `-UseSystemDns`. За повільного послідовного завантаження доступний параметр `-ParallelRanges`. Обидва способи продовжують завантаження з тих самих файлів `.partial`. Для окремої групи доступні `-Family flux` і `-Family wan`. Перед завантаженням перевірте ліцензії, ресурсний стан і [реєстр моделей](MODEL_REGISTRY.md).
4. Запустіть `Start-Studio.cmd`, відкрийте [127.0.0.1:8188](http://127.0.0.1:8188). Сервер прив'язаний до IPv4 loopback. Прапорець `--offline` також вимикає партнерські вузли і мережеві запити фронтенду. Команда не використовує зовнішню авторизацію.
5. `studio/extra_model_paths.yaml` під'єднує checkpoints, VAE, LoRA та embeddings AUTOMATIC1111 за оригінальними шляхами. Налаштування, бібліотека workflows і база ComfyUI розміщені в `media/user`. Активні медіа, кеші й тимчасові файли розміщені під коренем зі `studio/storage-root.txt`. Інструменти, яким потрібні ті самі шляхи кешів і тимчасових файлів, запускайте з консолі `Start-Studio.cmd --shell`. [Карта сховища](STORAGE.md)

Для окремого встановлення музичної моделі запустіть `.\tools\Install-StudioModels.ps1 -Family ace-step`. Профіль містить один checkpoint Turbo AIO розміром 10 ГБ. Для запуску використовуються штатні вузли ComfyUI. [Реєстр ACE-Step](MODEL_REGISTRY.md#ace-step-15-turbo-aio)

Параметр `-UseMirror` використовує ModelScope для записів зі звіреним дзеркалом Comfy-Org. Будь-який файл у підсумку має збігатися за розміром і SHA-256 з реєстром. [Wan 2.2 на ModelScope](https://modelscope.cn/models/Comfy-Org/Wan_2.2_ComfyUI_Repackaged) · [FLUX.2 Klein на ModelScope](https://modelscope.cn/models/Comfy-Org/flux2-klein-4B)

Якщо студію вже запущено, використовуйте чинний сервер. Якщо порт зайнято іншим застосунком, перевірте, кому він належить, перш ніж змінювати конфігурацію. Для завершення вручну запущеної студії натисніть Ctrl+C в її консолі після завершення черги.

## Монтажне й голосове середовище

| Компонент | Перевірена версія та розташування |
| --- | --- |
| Node.js / npm | 24.21.0 / 11.19.0, `C:\Program Files\nodejs` |
| Remotion | 4.0.549, `production/video/node_modules`, залежності в `package-lock.json` |
| Chrome Headless Shell | 158.0.8127.2, `production/video/node_modules/.remotion`, браузер рендера Remotion |
| FFmpeg / FFprobe | 7.1.1 з Krita. Експорт MP4 використовує `libopenh264` і AAC. Накладання тексту виконує Remotion |
| Piper TTS | 1.9.0, ізольоване `production/voice/.piper` |
| Faster-Whisper | 1.2.1, ізольоване `production/voice/.whisper`, локальна модель base й CPU int8 |

Встановлену збірку запускайте з кореня студії. Для відновлення відсутньої частини використовуйте `npm ci` у `production/video` і `ensureBrowser()` з того самого каталогу. Для голосового середовища створіть окремі venv на Python 3.12 й відновіть їх із `production/voice/piper-tts.lock.txt` та `production/voice/faster-whisper.lock.txt`. Моделі завантажує `production/voice/install_models.ps1` із зафіксованих ревізій. [Рендерер Remotion](https://www.remotion.dev/docs/renderer/render-media) · [Браузер Remotion](https://www.remotion.dev/docs/renderer/ensure-browser)

Remotion надає безплатну ліцензію для фізичних осіб і компаній до трьох осіб за його умовами. Тестові рендери позначаються `isProduction: false`. Офіційні Remotion Skills встановлено у `.agents/skills` із ревізії `95b307d6c8b2de01548b5c8f8a1e396c18c83bbd`. [Умови Remotion](https://www.remotion.dev/pricing) · [Офіційні Skills](https://github.com/remotion-dev/skills/tree/95b307d6c8b2de01548b5c8f8a1e396c18c83bbd)

## HolosTTS у Voice Studio

Локальна збірка HolosTTS використовує ізольований Python 3.12, `holos-tts-onnx` 0.4, ONNX Runtime CPU 1.28 та `ipa-uk`. Корінь за замовчуванням — `runs/voice-quality-comparison/local`. Для іншого кореня задайте `STUDIO_HOLOS_ROOT`, зберігаючи підтеки `holos-onnx`, `holos-model` і `cc0-voices`. У `holos-model/voices.npz` використовується банк CC0 із `cc0-voices`, а `names.json` пов’язує назви профілів із CLI-ідентифікаторами. Для відновлення середовища використовуйте зафіксовані залежності й ревізії джерел. [Версії пакетів](runs/voice-quality-comparison/local/holos-onnx.freeze.txt) · [Ревізії ваг і голосових матеріалів](runs/voice-quality-comparison/local/download-sources.json) · [Ревізія фонемізатора](runs/voice-quality-comparison/local/ipa-revision.txt)

Синтез із локального бандла перевірено з `HF_HUB_OFFLINE=1` на Windows 11. INT8 у цьому середовищі використовує CPU. Окрема збірка FP32 із CUDA можлива за наявності сумісних ONNX Runtime GPU, CUDA та cuDNN. [CUDA Execution Provider](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html)

Mova-TTS 0.2.3 перевірено на CPU в `runs/voice-quality-comparison/local/mova-cpu` з локальними GGUF Q8_0 та NeuCodec ONNX. Авторизація Hugging Face потрібна для завантаження декодера. Збережені ваги працюють офлайн. Скрипт порівняння використовує `llama-cpp-python` 0.3.38, ONNX Runtime 1.28, готові пресети й підготовлений IPA. [Умови доступу NeuCodec](https://huggingface.co/neuphonic/neucodec-onnx-decoder) · [Протокол порівняння](runs/voice-quality-comparison/REPORT.md)
