# Локальное обезличивание файлов

Дважды щёлкните по `start.cmd`. Приложение откроется на `http://127.0.0.1:8770`. Оставьте окно запуска открытым на время работы. Чтобы остановить приложение, нажмите в этом окне Ctrl+C. Если DeepSeek недоступен, редактор запускается с OCR, правилами, детекторами объектов и ручными масками. Статус модели виден вверху окна. После устранения проблемы перезапустите приложение, чтобы подключить DeepSeek.

1. В «Профиле поиска» выберите категории для передачи подрядчику. Профиль сохраняется в этом браузере. Откройте PDF, фото или видео. При изменении применимых категорий текущий файл проверяется заново, а ручные маски и правки сохраняются.
2. Проверьте найденные области и снимите галочки у лишних совпадений. Статус поиска ведёт к участкам, которые требуют ручной проверки. Повторный поиск запускается на этих участках и сохраняет сделанные правки. Чтобы поправить найденную область, выберите её в списке и нажмите «Изменить границы». Для видео эта правка добавляет или меняет точку на текущем кадре.
3. Скачайте обработанную копию. Для видео включите «Сохранить звук», если нужен исходный звук.

| Вход | Обработка | Выход |
| --- | --- | --- |
| PDF до 32 МБ и 40 страниц | DeepSeek ищет чувствительные данные. Для сканов используется OCR. | PDF из изображений с записанными масками |
| JPG и PNG до 32 МБ и 24 Мп | Детекторы находят лица и номера. OCR и DeepSeek ищут текст для сплошной заливки. | PNG без исходных метаданных |
| MP4 с H.264 до 80 МБ, 60 с и 1080p, до 60 кадр/с | При расчётной длине до 360 кадров поиск идёт на частоте экспорта. Для остальных роликов поиск идёт с частотой 6 кадров/с, а положение масок между проверенными кадрами рассчитывается при экспорте. | MP4 с непрозрачными масками по умолчанию. Звук включается отдельно. |

Для видео результат зависит от видимости объекта и движения между проверенными кадрами. Быстрое движение, перекрытия и мелкие объекты проверяйте по всему ролику. Звуковая дорожка при сохранении переносится целиком.

Обработка выполняется на `127.0.0.1`. Приложение держит загруженный файл в памяти до закрытия вкладки либо до истечения 30 минут без запросов к файлу. Для чтения и кодирования FFmpeg использует рабочие файлы внутри `work`. Этот временный каталог удаляется после обработки.

## Запуск из исходников

Переносимая сборка Windows x64 лежит в папке `Redactor Windows` рядом с исходниками. Для новой версии выполните `python -B package_windows.py --name "Redactor Windows 2"` в каталоге исходников с Python 3.12 x64. Сборщик использует локальные модели и скачивает официальную встраиваемую сборку Python, закреплённые пакеты и тексты лицензий. Библиотеки Visual C++ x64 берутся из каталога redistributable установленной Visual Studio. Его можно указать явно через `--vc-redist`.

Установите Python-зависимости через `python -m pip install -r requirements.txt`. Локальные веса, языки OCR и программы на этом компьютере уже находятся в папке `work` рядом с `outputs`. При переносе сохраните структуру каталогов.

| Ресурс | Папка и имя файла |
| --- | --- |
| [llama.cpp b13146 для Windows x64 Vulkan](https://github.com/ggml-org/llama.cpp/releases/tag/b13146) | `work\llama\llama-server.exe` и DLL из архива |
| [Веса Qwen3-4B в формате GGUF (рекомендуется)](https://huggingface.co/Qwen/Qwen3-4B-GGUF) | `work\models\Qwen3-4B-Q4_K_M.gguf` |
| [Эмбеддинги Qwen3-Embedding-0.6B GGUF](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF) | `work\models\Qwen3-Embedding-0.6B-Q8_0.gguf` |
| [Веса DeepSeek в формате GGUF (альтернатива)](https://huggingface.co/lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF) | `work\models\DeepSeek-R1-0528-Qwen3-8B-Q4_K_M.gguf` |
| [Языки Tesseract](https://github.com/tesseract-ocr/tessdata_fast) | `work\tessdata\eng.traineddata`, `rus.traineddata`, `nor.traineddata` |
| [YuNet, модель OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/47534e27c9851bb1128ccc0102f1145e27f23f98/models/face_detection_yunet) | Сохраните `face_detection_yunet_2026may.onnx` как `work\media-models\yunet.onnx` |
| [YOLOX-tiny для автомобильных номеров](https://huggingface.co/Dominevo/dominevo-models/tree/97525ec7338a110d4303f500e9314ded8a29fbaa/plateDetection/yolox-tiny-plate/onnx) | Сохраните `dominevo-yolox-tiny-plate.onnx` как `work\media-models\plates.onnx` |
| [FFmpeg Essentials для Windows](https://www.gyan.dev/ffmpeg/builds/) | `work\ffmpeg\ffmpeg.exe` и `work\ffmpeg\ffprobe.exe` |

Автоматическая загрузка `llama.cpp`, `FFmpeg`, `Qwen3-4B` и `Qwen3-Embedding-0.6B`:

```powershell
python -B setup_runtime.py
```

Самопроверки экспорта, онтологии и коннекторов из каталога приложения:

```powershell
python -B verify.py
python -B verify_media.py
python -B verify_hub.py
python -B verify_foundry.py
python -B verify_security.py
python -B verify_gpu_stack.py
```

## Единая онтология, Foundry Studio, RBAC и криптохранилище (`hub.py`, `foundry.py`, `security.py`)

Кнопка **«Онтология · AIP»** в верхней панели редактора (или CLI `python -B hub.py ...`) открывает локальную операционную консоль Palantir-класса поверх `work\knowledge.db`:
- **Коннекторы и инжест**: `PDF`, `DOCX`, `XLSX`, `CSV/TSV`, `EML` (с рекурсивным разбором вложений), `HTML`, `JSON/JSONL`, `MD/TXT`, `ZIP`, фото, видео, аудио, локальные папки (`auto-watch`), веб-URL (с защитой от SSRF) и SSL IMAP.
- **Foundry Бизнес-онтология и MMDP**: автоматическая материализация объектов `Contract`, `Invoice`, `Payment`, `Counterparty` (MDM по `ИНН` / `Org.nr` / `VAT`), `Obligation`, `Incident`; автосверка платежей, генерация действий (`ontology_actions`), Zero-Copy виртуальные таблицы (`.csv/.tsv/.jsonl/.sqlite`), песочница read-only SQL с C-level маскированием (`sqlite3.set_authorizer`), HyperAuto-пайплайны и in-memory симулятор сценариев «Что-если».
- **Шифрование на диске и Zero-Trust RBAC (`security.py`)**: бинарные исходники `source_blobs` и чувствительные поля таблиц шифруются аппаратным **AES-256-GCM** (OpenSSL / Windows CNG `bcrypt.dll`) со слепым хеш-индексом **HMAC-SHA256** и нулевым присутствием открытых ПДн в FTS5-индексах и на диске. Мастер-ключ запечатывается через **Windows DPAPI** или парольную фразу **PBKDF2-HMAC-SHA256 (600 000 итераций)** и может быть стёрт из ОЗУ (`LOCK`, `HTTP 423`) с сохранением работы `DECLASSIFIED` дашбордов. Ролевая модель (`ADMIN`, `ANALYST`, `AUDITOR`, `CONTRACTOR`) изолирует подрядчиков в контуре `DECLASSIFIED` (`HTTP 403` + запись `RBAC_DENIED` в `audit_log`).

## Коды клиентов в таблицах

Включите категорию «Номер документа / ID». Редактор проверит соседние значения на четырёх сторонах от подписи. На сканах таблиц дополнительный проход OCR использует копию без сетки. Проверьте маски вручную, особенно при нескольких числах рядом. [Поддерживаемые подписи и результаты испытаний](../../evaluation/small-qwen/SPATIAL.md).
