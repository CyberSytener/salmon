# Оценка детектора Salmon

Пять семейств синтетических одностраничных PDF на русском, английском и норвежском. Набор содержит 800 PDF с текстовым слоем и 200 растровых сканов. Часть документов содержит только служебный текст. Разметка хранит исходные значения полей и расположение на странице. Наборы из каталога `training` и восемь файлов пилота созданы отдельно.

## Как повторить

В командах используется встроенный Python переносимого редактора. Укажите его путь и каталог ресурсов установленной сборки. Модель работает в локальном экземпляре llama.cpp. Для повтора сравнительного прогона нужна сборка llama.cpp с CUDA. Веса GGUF требуется подготовить заранее. В отчёте сохраняется хеш каждого GGUF.

```powershell
$py = 'C:\path\to\Redactor Windows\runtime\python\python.exe'
$env:REDACTOR_RESOURCES = 'C:\path\to\Redactor Windows\resources'
$env:OMP_THREAD_LIMIT = '1'
& $py -B evaluation/test_email_hyphens.py
& $py -B evaluation/documents.py eval-data
& $py -B evaluation/benchmark.py prepare eval-data
& $py -B evaluation/benchmark.py run eval-data eval-results/rules
& $py -B evaluation/benchmark.py run eval-data eval-results/deepseek --weights 'C:\path\to\deepseek-8b.gguf' --runtime 'C:\path\to\llama-server.exe' --reasoning-budget 0 --compact-kv
& $py -B evaluation/benchmark.py run eval-data eval-results/qwen --weights 'C:\path\to\qwen.gguf' --runtime 'C:\path\to\llama-server.exe' --reasoning-budget 0 --compact-kv
& $py -B evaluation/pilot_pair.py 'C:\path\to\Redactor Windows' eval-results/pilot --weights 'C:\path\to\deepseek-8b.gguf' --runtime 'C:\path\to\llama-server.exe' --reasoning-budget 0 --compact-kv
& $py -B evaluation/video.py eval-results/video
& $py -B evaluation/video.py eval-results/video --tracks-bundle 'C:\path\to\Redactor Windows'
```

## Разметка и показатели

Режимы используют одни результаты распознавания и одинаковые категории. SHA-256 кеша OCR записывается с результатами. Режим с моделью добавляет её находки к правилам штатного детектора. Параметр `--sample` выбирает одни и те же 150 документов по фиксированному seed. Прогон на 1000 документах также считает результаты этого поднабора для сопоставления моделей.

Находка считается точной при совпадении класса и полной строки после нормализации регистра и пробелов, с проверкой положения на странице. Каждую метку можно сопоставить один раз. Частичная строка даёт ложную находку и пропуск. Precision без предсказаний записывается как `null`. Время на документ учитывает ожидание ответа модели при восьми параллельных запросах. OCR и загрузка модели в него не входят. Эти показатели описывают точность извлечения сущностей. Геометрическое покрытие масок и сохранность контрольного текста проверяются отдельно по восьми экспортам.

## Видео

Два синтетических MP4 различаются рисунком внутри движущейся области, звуковой дорожкой и тегом. Проверка использует штатный экспорт и сравнивает все 48 декодированных кадров каждой пары, содержимое MP4 и наличие служебных потоков. На двух видео пилота проверяются автоматические непрозрачные маски. Скрипт декодирует готовый MP4 и сравнивает пиксели внутри размеченных областей лиц и номеров, читаемость строки статуса и список потоков. Совпадение экспортов для непрозрачной маски подтверждает удаление сигнала только для данного теста и заданных областей.
