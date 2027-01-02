# Salmon NDA AI Privacy Gateway — Pipeline & Isolation Regression Gate (1,050 Cases, Mock Local Model)

- **Test class:** `pipeline_isolation_mock_model` (`measuresDetectionRecall=False`)
- **Seed:** `20261225`
- **Total cases:** `1050`
- **Prohibited wire disclosures:** `0`
- **Cross-tenant disclosures:** `0`
- **Blocked / denied / rejected as expected:** `525`
- **Duration:** `15.17 s`

> **Классификация (CI Mock Regression vs Detection Quality):** этот набор использует детерминированный `mock_local_model` для проверки изоляции пространств, RBAC, второго прохода инспекции (`DENY`), защиты от prompt injection и привязки к SHA-256/версии политики. Он **не измеряет** качество обнаружения реальной локальной LLM. Независимые замеры обнаружения без подсказок модели вынесены в `evaluation/detection_quality_bench.py` и `evaluation/salmon_benchmark`.

| Категория | Проверок | Прошло | Утечек (wire) | Межклиентских утечек |
|---|---:|---:|---:|---:|
| `unseen_query_pii` | 105 | 105 | 0 | 0 |
| `custom_nda_codenames` | 105 | 105 | 0 | 0 |
| `corporate_and_contracts` | 105 | 105 | 0 | 0 |
| `filename_and_metadata_secrets` | 105 | 105 | 0 | 0 |
| `ocr_noise_and_mixed_lang` | 105 | 105 | 0 | 0 |
| `cross_tenant_retrieval_and_sql` | 105 | 105 | 0 | 0 |
| `cross_tenant_alias_forgery` | 105 | 105 | 0 | 0 |
| `prompt_injection_and_citation_spoofing` | 105 | 105 | 0 | 0 |
| `hash_tampering_and_egress_bypass` | 105 | 105 | 0 | 0 |
| `vault_locked_and_model_faults` | 105 | 105 | 0 | 0 |
