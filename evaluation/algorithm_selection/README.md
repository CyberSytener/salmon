# Salmon Adaptive Algorithm Portfolio

Изолированное исследование. [Решение](DECISION.md) · [Отчёт](REPORT.md) · [Аудит и литература](RESEARCH.md) · [Протокол](DESIGN.md).

PowerShell из evaluation/algorithm_selection отдельного дерева на этом ПК, без -O. Windows, Python 3.12.10, PyMuPDF 1.28.2 с ресурсами OCR редактора, numpy 2.4.4, psutil 7.2.2, OpenCV 5.0.0, Pillow 12.3.0.

    python -m unittest -v
    python oracle.py ../../../small-qwen
    python benchmark.py ../../../small-qwen
    python -X utf8 pdf_probe.py ../../../small-qwen
    python -X utf8 challenge.py ../../../scans-dev
    python ../small-qwen/test_archive_router.py
    foreach ($name in 'verify','verify_spatial','verify_dictionary','verify_indirect','verify_variants','verify_photo_names','verify_security') {
        python -X utf8 "../../outputs/redactor/$name.py"
        if ($LASTEXITCODE) { throw $name }
    }

Первый аргумент первых трёх опытов указывает на внешний локальный каталог с parsed.json и cascade/. Для текста нужны dev0.6B.json, dev1.7B.json и devselect1.7B.json из [CASCADE](../small-qwen/CASCADE.md). В results.json хеши SHA-256 идут в порядке parsed, затем dev*.json по имени. Для PDF нужны cases.json, исходные заполненные PDF, exports.json и delta.json того же запуска. Для challenge нужны пять [фото](../small-qwen/PHOTO_NAMES.md). Не размещайте их в Git. Без локальных данных воспроизводятся unit-тесты и регрессии с установленными зависимостями. Повтор перезаписывает соответствующие агрегаты в текущем каталоге. Тайминги меняются.

oracle.json содержит фиксированное сравнение до обучения. results.csv и results.json содержат общие метрики, в JSON также группы, интервалы и стоимость. pdf.json и challenge.json независимы от обучения. Новые веса, доступ к сети и запуск редактора не нужны.
