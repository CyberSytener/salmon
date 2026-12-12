# Redactor

Локальный редактор для обезличивания PDF, фото и видео на Windows. Исходники, сценарии сборки и тестовые файлы находятся в [outputs/redactor](outputs/redactor). [Карта работ](outputs/product-roadmap.docx)

## Рабочие веса

Переносимая сборка использует **Salmon LoRA 4B v4**. Репозиторий содержит её GGUF в двух частях Git LFS, исходный обучаемый адаптер PEFT, токенизатор и протокол обучения. SHA-256 GGUF — `94af1faeffd21caeb806ec5c754682c9f5c0687cc219f46e6d0ea41fbd9891f3`. Сборщик проверяет GGUF и файлы адаптера, запускатель сверяет GGUF перед запуском модели. [Манифест весов](weights/salmon-4b.json) · [Адаптер](weights/salmon-4b/adapter)

```powershell
git lfs install
git lfs pull
python weights/restore.py --model salmon-4b
```

Скрипт проверяет SHA-256 каждой части и итогового файла в `work/models`. Для воспроизведения предыдущего пилота с DeepSeek 8B используйте `python weights/restore.py --model deepseek`. [Манифест DeepSeek](weights/manifest.json)

## Доработка модели

Для продолжения обучения Salmon загрузите базовый Qwen3-4B и адаптер `weights/salmon-4b/adapter`. Три SHA-256 исходных шардов записаны в протоколе. [Протокол](weights/salmon-4b/training.json) · [Обучение, экспорт и проверка в офлайн-VM](training/README.md)

## Запуск и сборка

Установите зависимости Python 3.12, распакуйте llama.cpp и FFmpeg из ссылок в инструкции проекта. OCR-языки и ONNX-детекторы лежат в `work`. Для запуска из исходников используйте `outputs/redactor/start.cmd`. Для переносимой сборки выполните `python outputs/redactor/package_windows.py`. Сборщик использует распакованный FFmpeg и исходный архив `work/ffmpeg-essentials.zip` для включения лицензии. [Инструкция проекта](outputs/redactor/README.md), [состав проверенной сборки](docs/portable-build/THIRD_PARTY.txt)

## Пилот

- [Пилотный набор A/B](outputs/redactor/pilot/README.md)
- [Сложные PDF и фото](outputs/redactor/pilot/Challenges/README.md)
- [Автоматический прогон шести исходных файлов](outputs/pilot-offline-automatic/Отчёт.md)
- [Salmon LoRA v4, восемь автоматических экспортов и сравнение трёх моделей на 1000 документах](evaluation/results/salmon-v4/README.md)
- [Предыдущая проверка восьми сложных исходников](outputs/pilot-ocr-challenges-label/Отчёт.md)
