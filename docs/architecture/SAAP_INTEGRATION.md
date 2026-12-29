# SAAP Cycle 03 Integration Architecture

Реализация: [`outputs/redactor/saap_hooks.py`](../../outputs/redactor/saap_hooks.py) и [`outputs/redactor/perf_metrics.py`](../../outputs/redactor/perf_metrics.py).

## Режимы выполнения (`HookMode`)
1. **`DISABLED`** *(по умолчанию для всех 5 хуков)* — обработчик не вызывается, нулевые накладные расходы.
2. **`SHADOW`** — обработчик получает изолированный `deepcopy` входов; записываются только числовые дельта-метрики и код ошибки (если была); **производственный результат возвращается без изменений**.
3. **`REVIEW_ONLY`** — разрешено только добавление новых находок, принудительно помеченных `reviewOnly=True`, `mandatory=False`, `uiState="REVIEW_REQUIRED"`; любые попытки удалить или ослабить существующие маски игнорируются.
4. **`ENABLED`** — требует явного флага `review_approved=True` при регистрации; сохраняет все `mandatory=True` находки и блокирует тихое авто-отклонение (`HOOK_DROP_BLOCKED` → `REVIEW_REQUIRED`).

## Точки подключения
- `targeted_ocr_recovery`
- `address_detection`
- `evidence_arbitration`
- `mask_geometry_refinement`
- `performance_instrumentation`

## Локальная диагностика производительности
`GET /api/metrics/perf` возвращает только числовые агрегаты (`load`, `dispatcher`, `perf`: `pdf_parsing`, `ocr_primary`, `ocr_recovery`, `structural_analysis`, `rule_detection`, `dictionary_matching`, `pack_detection`, `model_inference`, `arbitration`, `export`, `verification`, `peakRssMiB`). Удалённой телеметрии нет; PII не сохраняются.
