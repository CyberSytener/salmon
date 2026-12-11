"""Collect accepted pairs from a pilot of the Windows redactor."""

import csv
import math
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median


COLUMNS = ("participant", "scheme", "compute", "environment", "order", "format", "variant", "mode",
           "seconds", "quality")
FORMATS = {"pdf": "PDF", "photo": "Фото", "video": "Видео"}
MODES = ("manual", "assisted")
COMPUTE = ("gpu", "cpu")
ENVIRONMENTS = {"native": "Физический ПК", "sandbox": "Песочница"}
SCHEMES = {
    "1": (("manual", "A"), ("assisted", "B")),
    "2": (("assisted", "A"), ("manual", "B")),
    "3": (("manual", "B"), ("assisted", "A")),
    "4": (("assisted", "B"), ("manual", "A")),
}


def parse_row(row):
    participant, scheme, compute, environment, order, kind, variant, mode, seconds, quality = (
        row[key] for key in COLUMNS
    )
    if not (re.fullmatch(r"[A-Za-z0-9_-]{1,24}", participant) and
            scheme in SCHEMES and compute in COMPUTE and environment in ENVIRONMENTS and kind in FORMATS and
            quality in ("pending", "passed", "failed")):
        raise ValueError("Некорректный код участника или параметры задания.")
    slot = int(order) - 1 - 2 * list(FORMATS).index(kind)
    if slot not in (0, 1) or SCHEMES[scheme][slot] != (mode, variant):
        raise ValueError("Режим и вариант расходятся со схемой участника.")
    duration = float(seconds)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Время должно быть больше нуля.")
    return participant, scheme, compute, environment, kind, mode, duration, quality


def load_rows(paths):
    sessions = {}
    unique = {}
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if tuple(reader.fieldnames or ()) != COLUMNS:
                raise ValueError(f"{path.name} — неверные заголовки CSV.")
            for line, row in enumerate(reader, start=2):
                try:
                    record = parse_row(row)
                    participant, scheme, compute, environment, kind, mode, *_ = record
                    settings = (scheme, compute, environment)
                    if sessions.setdefault(participant, settings) != settings:
                        raise ValueError("Для одного участника указаны разные схемы, среды или режимы GPU/CPU.")
                    key = (participant, kind, mode)
                    if unique.setdefault(key, record) != record:
                        raise ValueError("Две разные записи одного задания. Оставьте окончательный CSV.")
                except (TypeError, ValueError) as error:
                    raise ValueError(f"{path.name}, строка {line} — {error}") from None
    return list(unique.values())


def summarize(records):
    groups = defaultdict(lambda: defaultdict(dict))
    for participant, _, compute, environment, kind, mode, seconds, quality in records:
        groups[(environment, compute)][participant][(kind, mode)] = (seconds, quality)

    lines = ["# Результаты пилота", "",
             "Сравнение учитывает пары заданий, где проверяющий принял обе копии. "
             "Непринятые, незавершённые и ещё не проверенные задания видны в таблице качества.", "",
             "| Среда | Формат | Пар с замером | Принятых пар | Вручную, медиана | С поиском, медиана | Экономия |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for (environment, compute), participants in sorted(groups.items()):
        for kind, label in FORMATS.items():
            keys = [(kind, mode) for mode in MODES]
            pairs = [tuple(data[key] for key in keys) for data in participants.values()
                     if all(key in data for key in keys)]
            accepted = [(manual[0], assisted[0]) for manual, assisted in pairs
                        if manual[1] == assisted[1] == "passed"]
            cells = ["—", "—", "—"]
            if accepted:
                manual, assisted = map(median, zip(*accepted))
                saving = 100 * (1 - assisted / manual)
                cells = [f"{manual:.2f} с", f"{assisted:.2f} с", f"{saving:.1f}%"]
            mode = f"{ENVIRONMENTS[environment]}, {compute.upper()}"
            lines.append("| " + " | ".join([mode, label, str(len(pairs)), str(len(accepted)), *cells]) + " |")

    lines.extend(["", "## Качество копий", "",
                  "| Среда | Формат | Обработка | Принято | Ошибки | Ожидает проверки | Без замера |",
                  "| --- | --- | --- | ---: | ---: | ---: | ---: |"])
    for (environment, compute), participants in sorted(groups.items()):
        for kind, format_name in FORMATS.items():
            for mode, label in zip(MODES, ("Вручную", "С поиском")):
                key = (kind, mode)
                outcomes = [value[key][1] for value in participants.values() if key in value]
                counts = " | ".join(str(outcomes.count(status)) for status in ("passed", "failed", "pending"))
                where = f"{ENVIRONMENTS[environment]}, {compute.upper()}"
                lines.append(f"| {where} | {format_name} | {label} | {counts} | {len(participants) - len(outcomes)} |")
    lines.extend(["", "Экономия равна 100 × (1 − медиана времени с поиском / медиана времени вручную). "
                  "Цель пилота — от 30% при сохранении качества. На малом числе пар смотрите также на исходные времена.", ""])
    return "\n".join(lines)


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) == 2 else Path(__file__).parent / "Results"
    files = sorted(folder.glob("pilot-*.csv"))
    if not files:
        raise SystemExit("Положите выгруженные pilot-*.csv в папку Pilot/Results.")
    try:
        records = load_rows(files)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None
    if not records:
        raise SystemExit("В журналах ещё нет завершённых заданий.")
    target = folder / "summary.md"
    target.write_text(summarize(records), encoding="utf-8")
    print(f"Отчёт сохранён в {target.name}")


if __name__ == "__main__":
    main()
