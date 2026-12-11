# Redactor

Локальный редактор для обезличивания PDF, фото и видео на Windows. Исходники, сценарии сборки и тестовые файлы находятся в [outputs/redactor](outputs/redactor). [Карта работ](outputs/product-roadmap.docx)

## Рабочие веса

В [weights](weights) лежат три части **того самого** файла `DeepSeek-R1-0528-Qwen3-8B-Q4_K_M.gguf`, который использовался при проверке приложения. Размер собранного файла — 5 027 782 720 байт. Части хранит Git LFS.

```powershell
git lfs install
git lfs pull
python weights/restore.py
```

Скрипт проверяет SHA-256 каждой части и собранного файла, затем сохраняет GGUF в `work/models`. [Манифест](weights/manifest.json), [лицензия модели](docs/portable-build/licenses/DeepSeek.txt), [источник квантованных весов](https://huggingface.co/lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF)

## Доработка модели

[Пайплайн дообучения, экспорта GGUF и офлайн-приёмки](training/README.md)

В этом проекте рабочий файл GGUF применяется для инференса. Для LoRA или другого дообучения начните с [исходного чекпойнта DeepSeek в safetensors](https://huggingface.co/deepseek-ai/DeepSeek-R1-0528-Qwen3-8B/tree/6e8885a6ff5c1dc5201574c8fd700323f23c25fa). В репозитории находятся реальные рабочие GGUF-веса, правила поиска, OCR и обработка масок. Исходный чекпойнт для обучения загружается по указанной зафиксированной ревизии. После обучения экспортируйте модель в GGUF и повторите проверки пилота.

## Запуск и сборка

Установите зависимости Python 3.12, распакуйте llama.cpp и FFmpeg из ссылок в инструкции проекта. OCR-языки и ONNX-детекторы лежат в `work`. Для запуска из исходников используйте `outputs/redactor/start.cmd`. Для переносимой сборки выполните `python outputs/redactor/package_windows.py`. Сборщик использует распакованный FFmpeg и исходный архив `work/ffmpeg-essentials.zip` для включения лицензии. [Инструкция проекта](outputs/redactor/README.md), [состав проверенной сборки](docs/portable-build/THIRD_PARTY.txt)

## Пилот

- [Пилотный набор A/B](outputs/redactor/pilot/README.md)
- [Сложные PDF и фото](outputs/redactor/pilot/Challenges/README.md)
- [Автоматический прогон шести исходных файлов](outputs/pilot-offline-automatic/Отчёт.md)
- [Последняя проверка восьми сложных исходников](outputs/pilot-ocr-challenges-label/Отчёт.md)
