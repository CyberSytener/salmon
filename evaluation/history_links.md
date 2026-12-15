# Salmon · история названий и адресов

Снимок организаций получен из [открытого API BRREG](https://data.brreg.no/enhetsregisteret/api/dokumentasjon/no/). История адресных полей получена через [GLEIF field modifications](https://www.gleif.org/en/newsroom/blog/transforming-data-into-opportunities-metric-in-motion-viewing-data-by-whats-changed). Дата обновления GLEIF отражает публикацию изменения. Изменения строк адреса и индекса дают эталон для связи записей, но не доказывают физический переезд. Для теста переименований используется прежнее имя и текущий адрес BRREG. Для дополнительного адресного теста используется нынешнее имя и прежние поля адреса, опубликованные в один день.

## Воспроизведение

Из корня Salmon с установленными зависимостями и локальными весами. Используйте сохранённые файлы brreg.gz и address-snapshot с исходного прогона. Режим prepare создаёт исходные файлы JSONL и основной тест. Дополнительный шаг добавляет адресные примеры в train.jsonl, поэтому запускайте его один раз после prepare. Флаг --extend добавляет только адресные тесты из более поздней копии кеша address. Используйте его один раз, если кеш отличается от address-snapshot.

```powershell
python -B evaluation/history_links.py prepare $run $old $previous $bundle
python -B evaluation/history_address_cases.py $run $previous
python -B evaluation/history_address_cases.py $run $previous --extend
python -B training/pipeline.py train --base $base --init-run "$previous/run" --train-data "$run/train.jsonl" --validation-data "$run/validation.jsonl" --output "$run/run" --link-task --batch-size 4 --accumulate 2 --learning-rate 0.00006 --max-length 512
python -B training/pipeline.py export --base $base --run "$run/run" --llama-cpp $llama --quantizer $quantizer --output "$run/run/export"
python -B evaluation/history_links.py before $run $old $previous $bundle
python -B evaluation/history_links.py after $run $old $previous $bundle
python -B evaluation/score_history.py $run $old $previous
python -B evaluation/lookup_history.py "$run/brreg.gz" "$run/test.json" "$run/registry-lookup.json" --benchmark
python -B evaluation/test_company_match.py
```

Переменные old и previous указывают на предыдущие запуски LinkTune и Multi. Bundle — папка, содержащая Salmon Windows. Base — оригинальные safetensors Qwen3 4B. GLEIF может ограничить частоту запросов. Команда gleif_history.py принимает raw/pairs.json предыдущего запуска и папку для кеша, использует ранее сохранённые ответы и прекращает новые запросы при HTTP 429.

## Инструмент без вызова модели

lookup_history.py принимает снимок BRREG, массив запросов и путь результата. У запроса обязательное поле name и необязательное date в ISO 8601. Инструмент ищет текущие и прежние зарегистрированные имена, при заданной дате проверяет период действия. Тест с датой использует начало периода прежнего имени из BRREG. Эта метрика применима только при наличии такой даты у входной записи. При нескольких кандидатах возвращает список и оставляет suggestion пустым. При одном кандидате возвращает его orgnr. Для испытания с ключом benchmark исключение организации задано журналом теста.

Эта проверка измеряет применимость официального архива, который содержит сами исторические записи. В основном сравнении RapidFuzz и GGUF сведения из исторического архива используются для формирования запроса и эталона, а каталог кандидатов содержит текущие имена. Сводки архивного поиска и модели интерпретируются с учётом этой разницы.

В пакетном поиске suggest_companies.py проверка needs_model пропускает модель, если правила уже выбрали вариант с высокой уверенностью или возможный ответ модели всё равно будет отклонён. Итоги всех сравнений хранятся вне основного графа.
