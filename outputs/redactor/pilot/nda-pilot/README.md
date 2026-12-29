# Salmon NDA Pilot — Norwegian Accounting (2 Isolated Matters)

Воспроизводимый офлайн-пилот полного клиентского цикла от загрузки документа до попиксельно проверенного экспорта PDF.  
Все данные полностью синтетические; JSON-отчёт не содержит PII.

## Состав сценария
1. **`fjord-bygg-no` (Bokmål):**
   - EHF 3.0 UBL XML-счёт (`125 000.00 NOK`, просрочен на 20 дней, `Org.nr`, `KID`, `IBAN`).
   - Гибридный PDF (`oppdrag-nordlys.pdf`) со встроенным вложением `factur-x.xml` (`4 800.00 EUR`), `Fødselsnummer`, `D-nummer`, `Kundenummer`, `Kontonummer`, NDA-кодовым именем и тройкой квазиидентификаторов.
2. **`vestland-havbruk-no` (Nynorsk):**
   - Бухгалтерская записка/счёт (`87 500.00 NOK`, `Organisasjonsnummer`, `Kundenr.`, `Kontonummer`, отдельное NDA-кодовое имя).

## Запуск
```bash
PYTHONPATH=outputs/redactor python3 -B outputs/redactor/pilot/nda-pilot/run_pilot_rehearsal.py
```

С сохранением обезличенного PDF и сводки без PII:
```bash
PYTHONPATH=outputs/redactor python3 -B outputs/redactor/pilot/nda-pilot/run_pilot_rehearsal.py --out /tmp/salmon-pilot-out
```

## Проверяемые гарантии
- Нулевой plaintext в SQLite/FTS5.
- Точные локальные `Decimal`-расчёты с разделением валют (`NOK` и `EUR` не суммируются).
- Межклиентская изоляция RBAC (`403` на поиске, шлюзе, расшифровке и Redactor-токене).
- Сохранение обязательной защиты при полном отключении `Community Packs` (`enabledPacks=[]`).
- Полное удаление вложения `factur-x.xml`, метаданных и текстового слоя + нативная проверка пикселей `(0, 0, 0)` через [`pdf_verify.py`](../../pdf_verify.py).
- Целостность цепочки аудита `SHA-256`.

## Ограничения
Пилот проверяет синтетические документы и офлайн-провайдер `mock`. Он не заменяет независимый security review, проверку на реальных сканах с камеры или тестирование Windows portable в чистой VM.
