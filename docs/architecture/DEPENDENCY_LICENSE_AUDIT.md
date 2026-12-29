# Dependency & License Audit Matrix (Public Alpha Prep)

**Статус:** `PENDING_DEPENDENCY_AUDIT` — финальные файлы `LICENSE` и `packs/LICENSE` **намеренно не созданы** до отдельного решения владельца проекта.  
**Автопроверка:** `python3 -B tools/license_audit.py --check` (или `--json`).

---

## 1. Обязательные зависимости (`outputs/redactor/requirements.txt`)

| Пакет | Версия | Лицензия | Тип | Примечание |
|---|---|---|---|---|
| `PyMuPDF` | `1.28.2` | **AGPL-3.0 / Commercial** | Сильный copyleft (dual) | Ключевой ограничитель для лицензии ядра Salmon при распространении |
| `Pillow` | `12.3.0` | `MIT-CMU` | Пермиссивная | Работа с изображениями и проверка пикселей |
| `numpy` | `2.4.4` | `BSD-3-Clause` | Пермиссивная | Матрицы/полигоны и проверка растров |
| `opencv-python` | `5.0.0.93` | `Apache-2.0` | Пермиссивная | Геометрия/видео/ONNX (проверить notice-файлы wheel) |

## 2. Опциональные зависимости режима Hub / Gateway / Dev

| Пакет | Лицензия | Назначение |
|---|---|---|
| `cryptography` | `Apache-2.0 OR BSD-3-Clause` | `AES-256-GCM`, `PBKDF2`, подпись `Ed25519` для пакетов |
| `onnxruntime` | `MIT` | Вспомогательные локальные ONNX-детекторы |
| `rapidfuzz` | `MIT` | Нечёткое сопоставление сущностей в Hub/Foundry |

> Внимание: при сборке Windows portable необходимо явно проверить, включается ли `cryptography` в поставку для работы Hub/Gateway/подписей пакетов, не ломая минимальный Redactor-режим.

## 3. Компоненты Windows Portable (`package_windows.py` / `THIRD_PARTY.txt`)

| Компонент | Лицензия | Файл уведомления |
|---|---|---|
| Python 3.12.10 embeddable | `PSF-2.0` | `runtime/python/Lib/site-packages/*.dist-info` |
| Microsoft VC++ x64 app-local CRT | Proprietary redistributable | Ссылка в `THIRD_PARTY.txt` |
| `llama.cpp` b13146 Vulkan | `MIT` | `docs/portable-build/licenses/llama.cpp.txt`, `LICENSE-LLVM-OpenMP` |
| `Qwen3-4B` + Salmon LoRA v4 | `Apache-2.0` | `salmon-4b.json`, `THIRD_PARTY.txt` |
| `tesseract-ocr/tessdata_fast` (`eng`, `nor`, `rus`) | `Apache-2.0` | `docs/portable-build/licenses/Tesseract-tessdata.txt` |
| `YuNet` (`yunet.onnx`) | `MIT` | `docs/portable-build/licenses/YuNet.txt` |
| `YOLOX-tiny` plate detector (`plates.onnx`) | `Apache-2.0` | `docs/portable-build/licenses/YOLOX-tiny-attribution.md` |
| `FFmpeg` Essentials 9.1 | **GPL-3.0 / LGPL-2.1+** (зависит от флагов сборки) | `FFmpeg-LICENSE`, `FFmpeg-README.txt` (`ffmpeg.exe -buildconf`) |
| `packs/*.salmonpack.json` (3 пакета) | `PENDING_DEPENDENCY_AUDIT` | Требуется утверждение владельца |

---

## 4. Матрица решений для владельца проекта

| Вариант | Ядро Salmon | Декларативные `packs/` | Влияние на коммерческую стратегию |
|---|---|---|---|
| **Вариант 1 (рекомендуемый при открытом коде без платной лицензии PyMuPDF)** | `GNU AGPL-3.0` | `Apache-2.0` (данные/правила отдельно от кода ядра) | Полная совместимость с `PyMuPDF` AGPL-3.0; защищает ядро от закрытых форков; позволяет коммерческую подписку/поддержку и двойное лицензирование |
| **Вариант 2 (пермиссивное ядро Apache-2.0 / MIT)** | `Apache-2.0` | `Apache-2.0` | Требует **либо** покупки коммерческой лицензии Artifex PyMuPDF (для всех пользователей? нет, только для распространяемой сборки при совместимых условиях — нужен юрист), **либо** замены/изоляции `PyMuPDF` (напр. `pypdfium2` BSD/Apache) |

**Дополнительно перед Public Alpha:** проверить флаги `ffmpeg.exe -buildconf` в Windows-архиве, убедиться в наличии `Qwen3.txt` в `docs/portable-build/licenses/` (сейчас скачивается при сборке через `NOTICE_URLS`), и подтвердить, что `packs/` распространяются как независимые декларативные JSON-артефакты.
