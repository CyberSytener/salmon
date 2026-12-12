# Дообучение и офлайн-приёмка

Сценарий загружает зафиксированный чекпойнт DeepSeek из `safetensors`, обучает LoRA-адаптер, объединяет его с исходными весами и выпускает GGUF Q4_K_M. Пилот проверяет результат автоматического экспорта в редакторе на восьми исходниках. [Закреплённая ревизия DeepSeek](https://huggingface.co/deepseek-ai/DeepSeek-R1-0528-Qwen3-8B/tree/6e8885a6ff5c1dc5201574c8fd700323f23c25fa)

## Среда и данные

На хосте нужны Windows x64, Python 3.12, PyTorch с поддержкой CUDA для QLoRA, Node.js и Git. Используйте исходники llama.cpp и бинарный `llama-quantize` из того же релиза. Слияние выполняется на CPU из неквантованных весов FP16. Оставьте на хосте порядка 32 ГБ ОЗУ и 80 ГБ свободного диска для исходника, промежуточных файлов и образа VM. Размер доступной VRAM для 8B зависит от длины последовательностей и окружения. [QLoRA](https://huggingface.co/docs/bitsandbytes/quickstart), [llama.cpp b13146](https://github.com/ggml-org/llama.cpp/releases/tag/b13146), [бинарные сборки PyTorch](https://pytorch.org/get-started/previous-versions/)

```powershell
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cu128
& $py -m pip install -r training/requirements.txt
git clone --depth 1 --branch b13146 https://github.com/ggml-org/llama.cpp.git training-runs/llama.cpp
& $py -m pip install -e training-runs/llama.cpp/gguf-py
npm ci --prefix work
```

Подготовьте два утверждённых файла JSONL в `training-data/`. Одна строка описывает пронумерованный текст для модели и ожидаемые находки. Цитата должна буквально встречаться в указанной строке. Для примеров без чувствительных данных используйте пустой массив `matches`.

```jsonl
{"lines":{"1":"Контакт подрядчика: sample@example.invalid","2":"Статус — требуется осмотр"},"matches":[{"line":1,"quote":"sample@example.invalid","kind":"contact"}]}
```

Приведённая запись показывает формат. Данные для обучения и валидации указываются явно. Сценарий отклоняет дубликаты между наборами, известные email восьми файлов пилота и записи, которые вышли бы за лимит токенов. Адаптер обучается на ответе в формате редактора. Утверждённые рабочие данные и веса прогонов хранятся локально.

Для воспроизводимого синтетического прогона сгенерируйте обе выборки:

```powershell
& $py training/make_synthetic.py training-data --extra-verified verified-training.jsonl --overwrite
```

Генератор создаёт 160 обучающих и 40 валидационных мультиязычных примеров (`EN` / `RU` / `NO`, включая многострочные адреса с сохранением префиксов `ул.`/`пер.`/`пр.`, таблицы `Leveringssted` и бизнес-документы Foundry с негативным контролем кодов оборудования `CH-204`) и при наличии флага `--extra-verified` объединяет их с человеко-подтверждёнными (`VERIFIED`) записями, выгруженными из `/api/hub/dataset/training`. Восемь файлов пилота остаются отдельным набором приёмки.

## Обучение, экспорт и сравнительный замер (`Qwen3-4B`)

```powershell
& $py training/pipeline.py fetch training-runs/qwen3-4b-base --preset qwen3-4b
& $py training/pipeline.py train --base training-runs/qwen3-4b-base --train-data training-data/train.jsonl --validation-data training-data/validation.jsonl --output training-runs/run-qwen3-4b
& $py training/pipeline.py export --base training-runs/qwen3-4b-base --run training-runs/run-qwen3-4b --llama-cpp training-runs/llama.cpp --quantizer work/llama/llama-quantize.exe --output training-runs/run-qwen3-4b/export
& $py training/eval_gguf.py --model work/models/Qwen3-4B-Q4_K_M.gguf --model training-runs/run-qwen3-4b/export/candidate.gguf --validation-data training-data/validation.jsonl
```

`training.json` фиксирует хеши входов и итоговую ошибку на валидации. Экспорт сверяет хеши базовых `safetensors`, сохраняет отдельный `candidate.gguf` и записывает его размер и SHA-256 в `candidate.json`. Для небольшого прогона на целевом GPU используйте `--max-steps 1` и подберите `--max-length` под размеченные записи.

## Проверка восьми экспортов в VM

При подготовке диска с кандидатом интернет на хосте доступен для установки инструментов. Для проверки нужна подготовленная Windows VM пилота с Edge и переносимой сборкой Redactor на рабочем столе. Используйте существующий каталог VM с QEMU, `windows.qcow2`, `uefi-vars.fd` и диском результатов `results.img` с меткой `PILOTRES`. Виртуальная NIC отключена. Запускатель ожидает ту же конфигурацию QEMU/WHPX, что и проверенная VM пилота.

```powershell
$candidate = 'training-runs/run-01/export/candidate.gguf'
$vm = 'C:\path\to\windows-pilot'
& $py training/vm_media.py $candidate training-runs/run-01/candidate.iso
& .\training\start_vm.ps1 -VmDirectory $vm -Iso 'training-runs/run-01/candidate.iso'
```

В гостевой Windows запустите `Run-QA.cmd` с диска `SALMON_QA`. Сценарий проверяет SHA-256 собранного GGUF и запускает отдельный экземпляр редактора с кандидатом на CPU. В Edge он открывает четыре PDF и четыре JPEG, дожидается поиска и выгружает копии без редактирования масок. После завершения выключите гостевую Windows, чтобы диск результатов был доступен для чтения на хосте.

```powershell
& $py training/accept.py --model $candidate --results-disk "$vm\results.img" --output training-runs/run-01/acceptance
```

Приёмка связывает журнал с SHA-256 кандидата, проверяет все восемь автоматических экспортов повторно и записывает `acceptance.json`. Нужны полное покрытие email по разметке и сохранность строк о дефекте и статусе. На фото с наклоном 8° отдельно проверяется подпись поля «Email:». Результат приёмки измеряет прохождение этого пилота.

## Проверка пайплайна

Обучение, слияние и квантование проверены на миниатюрной Qwen3 с тестовыми записями и одним шагом LoRA на CPU. Для проверки сценария VM текущий рабочий GGUF прошёл весь путь от отдельного ISO до проверки выгруженных копий на хосте. Результат базовой модели — 8 из 8 без ручных правок. [Приёмка базовых весов](baseline-acceptance.json)


## Поставка Salmon LoRA 4B v4

После `git lfs pull` выполните `python weights/restore.py --model salmon-4b`. Команда восстановит точный GGUF в `work/models` и проверит каждую часть и итоговый SHA-256. В `weights/salmon-4b/adapter` находятся исходные веса PEFT и конфигурация. Для продолжения обучения передайте каталог в `PeftModel.from_pretrained(base, adapter_dir, is_trainable=True)`, загрузив Qwen/Qwen3-4B со сверкой хешей трёх шардов из `weights/salmon-4b/training.json`.

Сборщик `python outputs/redactor/package_windows.py --name "Salmon Windows v4"` включает GGUF, адаптер, токенизатор и протокол обучения. Для существующего каталога ресурсов используйте `--resources`, при другом расположении GGUF — `--model`. Хеши проверяются при сборке, а GGUF также при каждом запуске модели.
