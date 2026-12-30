# SAAP Integration Status & Release Safety Audit

**Дата:** 30 декабря 2026 г.  
**Базовая продуктовая ветка (`origin/feat/nda-privacy-gateway`):** `2f76725e5faaa4e6a1cf26f021afe9a483e61e94` (включает `origin/main` @ `39b812ceb52257125ff63148d253d678913b20af` через `22a032d`).  
**Исследовательский снапшот SAAP от Codex (`origin/handoff/saap-cycles-01-03`):** `62752001e86fa4d70c68979561d22faaba2ece1c` (изолированный parentless-коммит, 123 файла в `evaluation/algorithm_selection/**` и `evaluation/salmon_benchmark/**`).  
**Интеграционная ветка стабилизации:** `integration/saap-release-safety` (`main` не изменялся и не сливался).

---

## 1. Разграничение источников: проверено напрямую vs пересказ / локальные артефакты Codex

### 1.1. Проверено напрямую в Git и/или исполнением тестов в этой среде
1. **Продуктовая ветка `origin/feat/nda-privacy-gateway` (`2f76725e5faaa4e6a1cf26f021afe9a483e61e94`):**
   - `outputs/redactor/{evidence_contract.py, saap_hooks.py, pdf_verify.py, salmon_packs.py, einvoice.py, nda_gateway.py, salmon_cli.py, server.py, hub.py, verify*.py}`.
   - `evaluation/{run_ci.py, gateway_leakage_bench.py, pilot_e2e_bench.py}` и `tools/license_audit.py`.
2. **Опубликованный снапшот Codex `origin/handoff/saap-cycles-01-03` (`62752001e86fa4d70c68979561d22faaba2ece1c`):**
   - Прочитаны и сверены напрямую все отчёты, решения, таблицы и JSON-артефакты Cycles 01–03:
     - Cycle 01: [`evaluation/algorithm_selection/REPORT.md`](../../evaluation/algorithm_selection/REPORT.md), [`DECISION.md`](../../evaluation/algorithm_selection/DECISION.md), `results.csv`, `results.json`, `pdf.json`, `challenge.json`.
     - Cycle 02: [`evaluation/algorithm_selection/cycle_02/CYCLE_02_REPORT.md`](../../evaluation/algorithm_selection/cycle_02/CYCLE_02_REPORT.md), [`DECISION.md`](../../evaluation/algorithm_selection/cycle_02/DECISION.md), `HOLDOUT_MANIFEST.json`, `comparison.csv`, `summary.json`, `arbitration.json`, `cpu.json`, `gpu.json`, `live.json`.
     - Cycle 03: [`evaluation/algorithm_selection/cycle_03/CYCLE_03_REPORT.md`](../../evaluation/algorithm_selection/cycle_03/CYCLE_03_REPORT.md), [`DECISION.md`](../../evaluation/algorithm_selection/cycle_03/DECISION.md), [`PRODUCTION_READINESS.md`](../../evaluation/algorithm_selection/cycle_03/PRODUCTION_READINESS.md), [`LEAKAGE_REPORT.md`](../../evaluation/algorithm_selection/cycle_03/LEAKAGE_REPORT.md), `comparison.csv`, `seal.json`, `summary.json`, `review_adapter.py`, `shadow.py`, `review_timer.py`.
     - Схемы и CLI бенчмарка: [`evaluation/salmon_benchmark/`](../../evaluation/salmon_benchmark/) (`schemas.py`, `core.py`, `*.schema.json`).
   - **Прямой прогон тестов SAAP в изолированном окружении:**
     - `evaluation.salmon_benchmark.test_benchmark`: **6/6 PASS**; все 5 режимов CLI (`validate`, `inspect`, `run`, `compare`, `report`) — **PASS**.
     - `evaluation/algorithm_selection/test_saap.py`: **9/9 PASS**.
     - `evaluation/algorithm_selection/cycle_02` (`metric_tests`, `test_evidence`, `test_acquire`, `test_controller`): **10/11 PASS** (`test_fold_disjoint` требует отсутствующий в снапшоте приватный кэш `../small-qwen/parsed.json`, о чём явно предупреждает handoff README).
     - `evaluation/algorithm_selection/cycle_03/test_cycle.py`: **6/6 PASS**.

### 1.2. Не опубликовано в Git (остаётся пересказом / внешними локальными артефактами Codex)
Поскольку `62752001e86fa4d70c68979561d22faaba2ece1c` опубликован как изолированный parentless-снапшот без родительской истории и бинарных кэшей:
- Исходные локальные коммиты ветки `research/adaptive-algorithm-portfolio` (`b7b4e389b59020d7de52f56a32a1ad51fe9b993e`, `fd21d5fa0a3c3c91903f0e5f22d349fc9dca5d49`, `4d4203307bf612a4949f3d2c5e9ecfad598c6987`, `b22848e326d32ed4f2f3d46251e98f88b29b32f6`, `f3cd5269171c7c5022e4e2b6ee0be49abee9269c`) **не присутствуют в графе Git** и известны только по таблице идентификаторов в handoff-описании Codex.
- Приватный кэш `small-qwen/parsed.json`, локальные адаптеры LoRA `0.6B` / `1.7B`, скачанные бланки US/UK PDF для `restore.py` и среда `training-cuda` (RTX 4060) **не включены** в репозиторий; GPU-замеры и пересчёт 349 форм проверены по зафиксированным в Git JSON/CSV-протоколам, но **не перезапускались на GPU** в этой Linux-среде.

---

## 2. Сводная верификация результатов (проверенные артефакты vs границы применимости)

| Результат | Проверенный источник в Git | Статус и границы интерпретации |
|---|---|---|
| **Cycle 01 (dev replay, 1 000 док. / 2 786 целей):** каскад `B` — 14 FN / 107 FP (`F1 96.35%`); объединение `C` — 4 FN / 327 FP; маршрутизаторы `D–G` уступили `B` по F1 и числу запросов | `evaluation/algorithm_selection/REPORT.md`, `results.csv` (`6275200`) | **Проверено по артефактам; решение `INCONCLUSIVE`** (нет holdout, ускорение ≥20% и бюджет 5% не подтверждены) |
| **Cycle 02 (арбитраж `A2` и контроллер `C5`):** `A2` дал 4 FN / 98 FP на dev, но 633 вхождения (5 строк в 358 док.) пересекались с обучением; на оставшихся 642 док. выигрыш по FN над `B` исчез. `C5` дал 327 FP и `44.1%` REVIEW | `cycle_02/CYCLE_02_REPORT.md`, `cycle_02/DECISION.md`, `cycle_03/LEAKAGE_REPORT.md` (`6275200`) | **Проверено по артефактам; `C5` и label-veto отклонены (`NO GO`)** |
| **Cycle 03 (однократно распечатанный набор: 349 англ. публичных форм US/UK, 15 серий, 1 745 синтетических вставок):** `P3` восстановил 698/698 адресов двух форматов (+15 внецелевых масок), но правила на CPU пропустили все 349 имён (`0/349` страниц без пропуска) | `cycle_03/CYCLE_03_REPORT.md`, `cycle_03/comparison.csv`, `seal.json` (`6275200`) | **Проверено по артефактам; набор израсходован (`SPENT`)**. Относится только к 2 синтетическим форматам адресов на англ. бланках, не к реальным норвежским документам |
| **Cycle 03 Targeted OCR (`P2`, 240 dpi):** восстановил 1/50 целей на 10 растрах за +120 мс по медиане; 300 dpi выигрыша не дал | `cycle_03/CYCLE_03_REPORT.md`, `TARGETED_OCR.md` (`6275200`) | **Проверено по артефактам; `REVIEW_READY` только для opt-in аддитивного пилота** |
| **Cycle 03 Геометрия (`MG6` при известном пустом бланке, 20 стр.):** снизил потерю тёмных пикселей с 95 734 до 7 735 при тех же 6 FN, но стресс-тест переполнения поля оставил **122 пикселя открытыми без предупреждения** | `cycle_03/CYCLE_03_REPORT.md`, `MASK_REFINEMENT.md`, `stress.json` (`6275200`) | **Проверено по артефактам; `RESEARCH_ONLY`** (автоматическое сужение масок запрещено) |
| **Cycle 03 GPU-подвыборка (10 нативных страниц):** `EA1`/`EA2` и `P6` (5 FN, 80 внецелевых масок, `F1 51.43%`) не воспроизвели экономию лишних масок `A2` относительно `P1` (6 FN, 77 внецелевых) | `cycle_03/CYCLE_03_REPORT.md`, `gpu_holdout.json` (`6275200`) | **Проверено по JSON-протоколу (GPU локально не перезапускался); `P6` = `NO GO`, `EA` = только `SHADOW`** |
| **CI Pipeline & Isolation Gates (`gateway_leakage_bench.py` 1 050 кейсов; `pilot_e2e_bench.py` 1 000 док.):** 0 запрещённых и 0 межклиентских раскрытий, `Decimal` 28/28 | Прямой запуск в Linux CI (`integration/saap-release-safety`) | **Проверено исполнением; класс `mock_pipeline_gate`** (`measuresDetectionRecall=False` — использует mock-модель, проверяет изоляцию, RBAC, инспекцию и математику, а не полноту LLM) |
| **Unassisted Detection Quality (`detection_quality_bench.py`):** 100% покрытие структурированных идентификаторов, контактов и пространственных полей на векторе и скане без подсказок; неразмеченные ФИО/адреса в свободном тексте без живой LLM честно фиксируются как пропуски | Прямой запуск в Linux CI (`integration/saap-release-safety`) | **Проверено исполнением; класс `detection_quality_unassisted`** (`mockModelUsed=False`, предсказания опечатываются SHA-256 до чтения gold-разметки) |

---

## 3. Сверка совместимости контрактов (`feat/nda-privacy-gateway` ↔ `handoff/saap-cycles-01-03`)

1. **`evidence_contract.py` (Evidence 1.0) ↔ SAAP Cycle 03:**
   - Совместимы инварианты разделения `Evidence`, `MaskDecision`, `UserResolution`, `VerificationRecord`, `confidence_calibrated=None`, группировка `dependency_group` на проход OCR и privacy-safe сериализация (`to_safe_log()`).
   - Прототипы Cycle 03 (`review_adapter.preview` возвращает кортеж `(existing, optional, hints, review_flag)`) **не совпадают напрямую** с сигнатурой обработчиков `saap_hooks.REGISTRY` (`dict -> list[dict]`) и требуют явного адаптера при любом будущем подключении. В текущем состоянии обработчики **не зарегистрированы**, все 5 слотов находятся в `HookMode.DISABLED`.
2. **Устранённый зазор безопасности в `saap_hooks.py`:**
   - В аудите handoff отмечено, что в режиме `ENABLED` проверка сохранности `mandatory` проверяла только присутствие `(page, box)` в `proposed_keys`, что теоретически позволяло обработчику вернуть тот же прямоугольник с `mandatory=False` / другой категорией.
   - **Исправлено:** `HookRegistry.run_findings_hook` теперь принудительно сохраняет `mandatory=True`, `reviewOnly=False`, `uiState="MANDATORY_MASK"` при любом совпадении `(page, box)` с обязательной находкой (покрыто регрессионным тестом в `verify_saap_and_packs.py`).
3. **Точки вызова хуков в `server.py`:**
   - `address_detection` и `evidence_arbitration` подключены к `saap_hooks.REGISTRY.run_findings_hook(...)` (в контексте пока передаются `page`, `ocrUsed`, `categories` без геометрии строк `lines`).
   - `targeted_ocr_recovery` и `mask_geometry_refinement` намеренно не вызываются из `server.py`, так как `PRODUCTION_READINESS.md` классифицирует их как `REVIEW_READY` (только отдельный аддитивный пилот) и `RESEARCH_ONLY`.
4. **`pdf_verify.py` ↔ `verify_spatial.py`:**
   - `export_pdf` проверяет каждый экспорт нативно через `pdf_verify.verify_exported_pdf`.
   - Пропуск `verify_spatial.py` в Linux устранён без ослабления проверок: добавлен выбор метрически совместимого с Arial шрифта `LiberationSans-Regular.ttf` (`fonts-liberation`) перед узким `DejaVuSans.ttf`, благодаря чему все 16 подтестов `test_languages_and_directions` (4 языка × 4 направления + `get_pixmap(clip=target) == 0`) проходят на Linux так же строго, как на Windows.

---

## 4. Исправленные релизные блокеры P0 и гигиена CI

1. **P0-1 — Fail-closed блокировка CLI-экспорта (`outputs/redactor/salmon_cli.py`):**
   - *Дефект:* `salmon_cli.py redact-pdf` записывал выходной PDF и возвращал `ok: True` (код `0`) даже при `ocrFailures > 0`, деградации модели (`model_status != "ok"` при `--use-model`) или наличии нерешённых элементов `reviewOnly` (`reviewPendingCount > 0` без `--include-review`).
   - *Исправление:* при `ocrFailures > 0`, `modelFailures > 0` или `reviewPendingCount > 0` экспорт блокируется до записи файла (`rc = 2`, `ok = False`, причины `OCR_FAILURE` / `MODEL_DEGRADED` / `UNRESOLVED_REVIEW`, нулевой PII в отчёте). Покрыто автотестами в `verify_alpha_workflow.py`.
2. **P0-2 — Блокировка выполнения устаревшего пакета после изменения политики или словарей workspace (`outputs/redactor/nda_gateway.py`):**
   - *Дефект:* `execute_request` и `compare_providers` проверяли только сохранённое в момент `prepare_request` поле `row["decision"]`, позволяя отправить ранее подготовленный пакет после ужесточения политики пространства (например, перевода в `STRICT_NDA` / `LOCAL_ONLY`, включения `requireApproval`, смены `allowedProviders`, подключения Community Pack или добавления нового NDA-термина).
   - *Исправление:* каждый подготовленный запрос в `gateway_requests` теперь криптографически привязывается к `policy_version` и `policy_hash` (включающему дайджест пользовательских NDA-терминов, исключений и решений `matter_different_people`). Любое изменение политики или словаря пространства обновляет `policy_hash`; попытка выполнить или сравнить устаревший пакет завершается отказом `SecurityError` (`HTTP 409`, `POLICY_DRIFT`), помечает запрос `STALE_POLICY` и пишет запись `EXECUTE_BLOCKED` в хеш-цепочку аудита.
3. **Разделение CI-регрессий с mock-моделями и тестов качества обнаружения + фиксация зависимостей:**
   - Версии всех пакетов CI зафиксированы в [`evaluation/requirements-ci.txt`](../../evaluation/requirements-ci.txt) синхронно с `outputs/redactor/requirements.txt` (`PyMuPDF==1.28.2`, `Pillow==12.3.0`, `numpy==2.4.4`, `opencv-python-headless==5.0.0.93`, `onnxruntime==1.32.0`, `cryptography==50.0.2`, `rapidfuzz==4.0.1`, `jsonschema==4.26.0`, `psutil==7.2.2`).
   - `evaluation/run_ci.py` и `.github/workflows/ci.yml` явно разделены на два контура: `--suite ci-regression` (включая `verify_spatial.py` на Linux и mock-изоляцию `gateway_leakage_bench.py` / `pilot_e2e_bench.py` с `measuresDetectionRecall=False`) и `--suite detection` (`detection_quality_bench.py` без mock-подсказок + изолированные тесты `salmon_benchmark` и `algorithm_selection`).

---

## 5. Оставшиеся блокеры перед публичной Alpha и слиянием в `main`

1. **Единое продуктовое решение по локальной LLM в поставке (`4B` vs каскад `0.6B/1.7B`) и слепой норвежский корпус:**
   - В runtime-скриптах (`start.ps1`, `salmon-4b.json`, `package_windows.py`) по-прежнему закреплена `Qwen3-4B-Salmon-LoRA`, тогда как каскад `0.6B/1.7B` остаётся исследовательским и не проверялся на независимом норвежском корпусе (`nb`/`nn`). Без модели CPU-правила пропускают неразмеченные имена в свободном тексте (подтверждено и в Cycle 03 `0/349`, и в `detection_quality_bench.py`).
   - Требуется слепой двухфакторный норвежский benchmark (новые макеты + новые семейства значений, `nb`/`nn`/сканы/фото, сравнение правил, живых `0.6B`, `1.7B`, `4B` и гибрида по протоколу раздела *Next experiment* из handoff).
2. **Юридическое утверждение лицензии и сторонних компонентов владельцем проекта (`PENDING_OWNER_APPROVAL`):**
   - Корневой `LICENSE` и `packs/LICENSE` намеренно отсутствуют до решения владельца по совместимости с `PyMuPDF` (`AGPL-3.0` / коммерческая лицензия) и бинарной сборкой `FFmpeg Essentials` (GPL/LGPL флаги сборки). Также требуется юридическая верификация статуса DPA при оказании услуг калибровки/поддержки.
3. **Проверка реальной Windows portable-сборки на чистой офлайн-машине:**
   - В Linux CI проверяется полнота манифеста `package_windows.py` (`missingAppFiles == []`) и кроссплатформенное ядро, но финальная переносимая сборка с `llama.cpp`, GGUF-весами и жёсткими лимитами памяти/времени процессора должна пройти приёмку на отдельной чистой Windows-VM без сети.
4. **Геометрическое переполнение полей форм:**
   - Стресс-тест Cycle 03 показал, что текст, выступающий за границы поля шаблона, может оставлять открытые пиксели (122 px) при сужении маски; `mask_geometry_refinement` должен оставаться `DISABLED` (`RESEARCH_ONLY`).
