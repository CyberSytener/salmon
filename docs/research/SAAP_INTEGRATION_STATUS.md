# SAAP Integration Status & Codex Synchronization

**Дата:** 29 декабря 2026 г.  
**Ветка Gemini:** `feat/nda-privacy-gateway` (база слияния с `origin/main` `39b812c` → коммит `22a032d`).  
**Роль документа:** единая точка синхронизации между производственной архитектурой Salmon (Gemini) и исследовательской веткой SAAP (Codex).

---

## 1. Прочитанные исследовательские материалы (источник проверки)

### 1.1. Проверено напрямую в Git (`origin/main` @ `39b812c`)
- [`evaluation/small-qwen/ARCHIVE.md`](../../evaluation/small-qwen/ARCHIVE.md)
- [`evaluation/small-qwen/CASCADE.md`](../../evaluation/small-qwen/CASCADE.md)
- [`evaluation/small-qwen/SPATIAL.md`](../../evaluation/small-qwen/SPATIAL.md)
- [`evaluation/small-qwen/REGISTRY.md`](../../evaluation/small-qwen/REGISTRY.md)
- [`evaluation/small-qwen/PHOTO_NAMES.md`](../../evaluation/small-qwen/PHOTO_NAMES.md)
- [`evaluation/small-qwen/INDIRECT.md`](../../evaluation/small-qwen/INDIRECT.md)
- [`evaluation/small-qwen/VARIANTS.md`](../../evaluation/small-qwen/VARIANTS.md)
- Модули и тесты: `outputs/redactor/{phrase_index.py, indirect.py, document_modules.py, media.py, evidence.py, resource_dispatch.py, verify*.py}`.

### 1.2. Недоступно в удалённом клоне (использовано только из предоставленного резюме)
Проверка `git ls-remote origin` показала только `refs/heads/main -> 39b812c`. Следующие артефакты **отсутствуют** в этой VM/клоне и не проверялись напрямую:
- Ветка `research/adaptive-algorithm-portfolio`
- Коммиты `b7b4e38` (Cycle 01) и `fd21d5f` (Cycle 02)
- Локальный каталог `C:/Users/Exempel/Desktop/salmon/saap/`
- `evaluation/algorithm_selection/**` (README, DESIGN, REPORT, DECISION, RESEARCH, `cycle_02/*`, `summary.json`)
- **Обновление от 29.12.2026:** по сообщению владельца проекта **SAAP Cycle 03 завершён** на стороне Codex (ветка локальна и не сливалась в `feat/nda-privacy-gateway`); следующее направление Codex — **норвежский benchmark и обнаружение имён**. Все 5 экспериментальных хуков в [`saap_hooks.py`](../../outputs/redactor/saap_hooks.py) остаются **`DISABLED`**. В текущей итерации Gemini соблюдена жёсткая граница отсутствия конфликтов (не затрагивались `evaluation/small-qwen/**`, `evaluation/algorithm_selection/**`, `training/**`, `weights/**`, `phrase_index.py`, `indirect.py`, `layout_modules.py`, `form_fields.py`, `form_learning.py`, `handwriting.py`, `discovery.py`, а также внутренняя логика `page_lines()` и `scan_page()` в `server.py`).

---

## 2. Подтверждённые vs неподтверждённые результаты

| Утверждение | Источник | Статус |
|---|---|---|
| Правила + 0.6B/1.7B каскад на dev-корпусе 1 000 док. / 2 786 целей: 14 FN / 107 FP (`F1 96.35%`) | `CASCADE.md` (проверено напрямую) + резюме | Предварительно (dev-корпус, не holdout) |
| Смешанный LoRA 0.6B ухудшил `general` (64/989/79.82%) и `roles` (6/0/72.73%) | `REGISTRY.md` (проверено напрямую) | Подтверждено — **не делать default** |
| Пространственный поиск закрыл 37/37 архивных счетов на CPU (ориг. 13.53 с, растр 42.78 с, 237 МиБ) | `SPATIAL.md` (проверено напрямую) | Подтверждено на одном семействе форм |
| Косвенные признаки (`indirect.py`): 89/89 уникальных троек, 18/18 повторяющихся (после настройки) | `INDIRECT.md` (проверено напрямую) | Предварительно (нужна независимая выборка) |
| Детерминированный арбитраж: 4 FN / 98 FP (`Det F1 98.20%`, `Cls F1 96.68%`, 996/1000 без пропусков) | Только резюме SAAP Cycle 02 | **Предварительно** (633 совпадения с обучением, нет полного holdout) |
| 4 оставшихся FN — английские адреса, не предложенные обеими моделями | Только резюме SAAP Cycle 02 | Принято как входное ограничение арбитратора |
| Adaptive OCR (IRS 2848): локальный повтор 240/300 dpi восстановил пропущенные телефоны; геометрия закрыла 0 FN, но потеряла 39 304 полезных тёмных пикселей | Только резюме SAAP Cycle 02 | Перспективно для Cycle 03 (hook готов, `DISABLED`) |
| GPU C0 p50 9.42 s vs C4 p50 10.56 s; ускорение ≥20% не подтверждено | Только резюме SAAP Cycle 02 | Не подтверждено; основной bottleneck — OCR |
| Пиксельная верификация экспорта PDF (`pdf_verify.py`, V01–V07) и изоляция workspace-токенов | Выполнено Gemini (`2d8ea1e`) | Подтверждено автотестами `verify_pdf_export.py` |
| На Linux `DejaVuSans.ttf`: `verify_spatial.py` даёт 8/16 падений подтестов `test_languages_and_directions` (фильтр MuPDF `clip` + более узкий шрифт) | Выполнено Gemini (прямой запуск) | Известное отличие среды (нативные пиксели `(0,0,0)`) |

---

## 3. Архитектурные изменения и отклонённые гипотезы

### Принято в production runtime
1. Целевой 7-этапный конвейер: `Acquisition → Structural Analysis → Candidate Generation → Evidence Arbitration → Policy Enforcement → Mask/Pseudonymize → Independent Export Verification`.
2. Единый контракт [`outputs/redactor/evidence_contract.py`](../../outputs/redactor/evidence_contract.py) с разделением `Evidence`, `MaskDecision`, `UserResolution`, `VerificationRecord`.
3. `confidence_calibrated = None` по умолчанию; зависимость происхождения `dependency_group` (напр. `ocr:tesseract:rus+eng+nor`) для всех OCR-детекторов.
4. Независимая попиксельная проверка `export_pdf` ([`pdf_verify.py`](../../outputs/redactor/pdf_verify.py)) с безопасными кодами ошибок без PII/OCR.
5. Изоляция `DOCUMENTS` по `X-Salmon-Workspace`, сброс UI-состояния при смене дела + `AbortController`, фрагмент-безопасный SSE (`StreamingAliasRehydrator`).
6. Общий `phrase_index.PhraseIndex` (с `is_exception` и `matter_different_people`) и `indirect.suggestions()` (повышение до `REVIEW`) в `NDAGateway`.
7. Декларативные `Community Packs` ([`salmon_packs.py`](../../outputs/redactor/salmon_packs.py)), pure-Python валидаторы, XXE-безопасный парсер `EHF 3.0 / Peppol UBL / Factur-X` ([`einvoice.py`](../../outputs/redactor/einvoice.py)).
8. Изолированные точки подключения Cycle 03 ([`saap_hooks.py`](../../outputs/redactor/saap_hooks.py)) — все по умолчанию **`DISABLED`**.
9. Локальная телеметрия стадий без PII ([`perf_metrics.py`](../../outputs/redactor/perf_metrics.py), `GET /api/metrics/perf`).

### Отклонено / оставлено выключенным
- Перевод `Qwen 0.6B LoRA` в профиль по умолчанию (ухудшает general/roles без независимого holdout).
- Универсальный обучаемый Micro Router.
- Sequential Controller `C5` (увеличил `REVIEW` с 7.7% до 44.1%).
- Stacking и сложное взвешенное голосование в production.
- Экспериментальный `A2` как автоматическое отклонение кандидатов по одной подписи.
- `GLiNER` или любая новая тяжёлая обязательная зависимость в `outputs/redactor/requirements.txt` (остаются ровно 4 пакета).

---

## 4. Подготовленные точки интеграции и ожидаемые контракты Cycle 03

| Hook ID (`saap_hooks.py`) | Режим по умолчанию | Ожидаемый контракт входа/выхода от Codex |
|---|---|---|
| `targeted_ocr_recovery` | `DISABLED` | `ctx -> list[Evidence-like] | None`; использует `dependency_group="ocr:recovery:<dpi>"` |
| `address_detection` | `DISABLED` | `{"findings", "context"} -> list[dict]`; для 4 оставшихся FN английских адресов |
| `evidence_arbitration` | `DISABLED` | `{"findings", "context"} -> list[dict]`; не может удалять `mandatory=True` |
| `mask_geometry_refinement` | `DISABLED` | `{"findings", "context"} -> list[dict]`; контроль потери полезных тёмных пикселей |
| `performance_instrumentation` | `DISABLED` | Подключается к `PERF_TRACKER` / `GET /api/metrics/perf` (только числа, без PII) |

---

## 5. Вопросы для Codex и потенциальные конфликты веток

1. **Holdout для A2 и адресов:** какой независимый корпус (не входящий в 633 пересечения) будет использован для решения о переводе `address_detection` или `evidence_arbitration` из `SHADOW` в `REVIEW_ONLY`?
2. **Метрика потери полезных пикселей:** какой допустимый порог потери нецелевых тёмных пикселей задаётся для `mask_geometry_refinement` (после скачка 3 222 → 39 304 в Cycle 02)?
3. **Унификация `verify_spatial.py`:** нужно ли фиксировать `DejaVuSans.ttf` в Linux-тесте отдельным ожиданием (отделив `clip`-ресемплинг MuPDF от нативной проверки пикселей `pdf_verify.py`)?
4. **Потенциальные конфликты при будущем merge с `research/adaptive-algorithm-portfolio`:** `outputs/redactor/server.py` (изменены `DOCUMENTS`, `export_pdf`, `scan_page`, `dispatch`), `outputs/redactor/package_windows.py` (`APP_FILES` и копирование `packs/`), `outputs/redactor/media.py` (`checked_masks`). Рекомендуется подключать компоненты Cycle 03 через `saap_hooks.REGISTRY.register(...)` без прямой правки `server.py`.

---

## 6. Handoff для Codex

- Ветка продукта: `feat/nda-privacy-gateway` (база `origin/main` `39b812c` уже слита).
- Production runtime предоставляет:
  - [`evidence_contract.py`](../../outputs/redactor/evidence_contract.py) — используйте `Evidence`, `MaskDecision`, `dependency_group` и `to_safe_log()` в независимых бенчмарках.
  - [`saap_hooks.py`](../../outputs/redactor/saap_hooks.py) — регистрируйте прототипы Cycle 03 в режимах `SHADOW` / `REVIEW_ONLY` (`ENABLED` требует `review_approved=True`).
  - [`perf_metrics.py`](../../outputs/redactor/perf_metrics.py) и `GET /api/metrics/perf` — замеряйте `pdf_parsing`, `ocr_primary`, `ocr_recovery`, `pack_detection`, `arbitration`, `export`, `verification`, `peakRssMiB`.
  - [`pdf_verify.py`](../../outputs/redactor/pdf_verify.py) — вызывайте как независимый оракул покрытия экспорта вместо 72-dpi `get_pixmap(clip=...)`.
- Не меняйте `outputs/redactor/requirements.txt` до согласования размера/лицензии/RAM/CPU-latency.
- **Лицензирование:** финальные `LICENSE` и `packs/LICENSE` намеренно не созданы (`PENDING_DEPENDENCY_AUDIT`) до отдельного аудита зависимостей и решения владельца проекта.
