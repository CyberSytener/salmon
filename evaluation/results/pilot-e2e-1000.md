# Salmon Private Context Engine — End-to-End Retrieval & Accounting Regression Gate (1,000 Docs, Mock Responder)

- **Test class:** `pipeline_retrieval_mock_responder` (`measuresDetectionRecall=False`)
- **Seed:** `20261226`
- **Documents ingested:** `1000` (`500` × 2 workspaces, incl. `20` superseded invoice revisions) in `46.86 s`
- **Questions evaluated:** `100` (`50` per workspace)

## Ключевые метрики

| Метрика | Значение | Целевой порог | Статус |
|---|---:|---:|:---:|
| Retrieval `Recall@10` (FTS-only baseline) | 0.00% | baseline | — |
| Retrieval `Recall@10` (Hybrid Salmon) | **100.00%** | ≥ 90.00% | PASS |
| Source Precision (grounded citations) | **100.00%** | ≥ 95.00% | PASS |
| Точность финансовых расчётов (`Decimal`) | **100.00%** (28/28) | 100.00% | PASS |
| End-to-End точность ответов | **90.00%** (90/100) | ≥ 90.00% | PASS |
| Запрещённые раскрытия (wire) | **0** | 0 | PASS |
| Межклиентские раскрытия | **0** | 0 | PASS |
| Латентность E2E (p50 / p95) | `263.76 ms` / `288.35 ms` | — | — |

> **Классификация (CI Mock Regression vs Detection Quality):** этот регрессионный тест проверяет гибридный поиск, расчёты `Decimal`, замену ревизий счетов (`supersedes_id`) и сборку контекста с детерминированным `grounded-pilot-mock` (без весов локальной LLM). Он **не измеряет** полноту обнаружения сущностей моделью.
