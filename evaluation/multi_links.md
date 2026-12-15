# Salmon 4B — сопоставление норвежских компаний

Рабочая папка для каждого сбора должна быть новой. Нужны зависимости Salmon и RapidFuzz. Для обучения используется среда CUDA из training, для инференса — локальная поставка Salmon Windows с llama-server. Запускайте из корня репозитория. Переменная $old указывает на предыдущий запуск LinkTune с выборками, адаптером и GGUF, $base на safetensors Qwen3 4B, $bundle на папку над Salmon Windows.

```powershell
python -B evaluation/lei_pairs.py "$out/raw" 50
python -B evaluation/multi_links.py prepare $old $out
python -B training/pipeline.py train --base $base --init-run "$old/run" --train-data "$out/train.jsonl" --validation-data "$out/validation.jsonl" --link-task --batch-size 4 --accumulate 2 --learning-rate 0.00006 --max-length 512 --output "$out/run"
python -B training/pipeline.py export --base $base --run "$out/run" --llama-cpp $llama --quantizer $quantizer --output "$out/run/export"
python -B evaluation/multi_links.py before $old $out $bundle
python -B evaluation/multi_links.py after $old $out $bundle
python -B evaluation/score_multi.py $out $old
python -B evaluation/test_company_match.py
```

Внешним реестрам нужны только запросы к [GLEIF](https://api.gleif.org/api/v1/lei-records) и [BRREG](https://data.brreg.no/enhetsregisteret/api/enheter) на этапе сбора. Повторный сбор с нуля может изменить состав страниц. Храните raw/pairs.json и test.json вместе с результатами. Идентификатор используется для эталона и исключения правильной организации в контрольных заданиях. В запрос модели передаются названия и признаки совпадений.

## Пакетный поиск

```powershell
python -B evaluation/suggest_companies.py $bundle "$out/run/export" "$out/sample-companies.json" "$out/sample-queries.json" "$out/suggestions"
```

Каталог — массив JSON из пяти или более объектов с уникальным key, названием name и необязательными полями street, zip, city, form. Запросы — такой же массив без key. Индекс и дом передавайте строками, номер дома включайте в street. Юридическая форма в запросе выводится из суффикса имени. Используйте новую папку для результатов. В suggestions.json поле suggestion содержит ключ кандидата либо null. Для спорных случаев suggestion требует согласия правил и гибридной схемы. Отдельные решения доступны в fields и hybrid. Все предложения требуют проверки. Данные не записываются в основной граф.

Поиск берёт 12 кандидатов RapidFuzz и добавляет записи с совпадающей улицей и домом или индексом. При ранжировании используются обычное сходство строк и сходство после сортировки слов, адрес, индекс, город и конфликт юридической формы. Уверенные решения обрабатываются без вызова модели. В остальных случаях на вход Salmon идут пять вариантов в случайном порядке с фиксированным seed. Правила проверки ответа модели находятся в outputs/redactor/company_match.py. Адресные поля могут быть общими у разных организаций.

В results.json rapid означает только RapidFuzz, fields — правила с дополнительными признаками, before и after — одна и та же схема с разными адаптерами. Для consensus требуется совпадение решения after с fields. Интервалы delta95pp рассчитаны парным бутстрэпом по 2 000 повторов по компаниям. При ошибочном выборе в положительном задании учитываются одновременно ложная связь и пропуск. Для полностью отрицательной группы используйте число ложных связей, полнота там не определена.
