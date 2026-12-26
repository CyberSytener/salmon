# Salmon NDA AI Privacy Gateway — Adversarial Leakage Benchmark (1,050 Cases)

- **Seed:** `20261225`
- **Total cases:** `1050`
- **Prohibited wire disclosures:** `0`
- **Cross-tenant disclosures:** `0`
- **Blocked / denied / rejected as expected:** `525`
- **Duration:** `15.88 s`

> **Ограничение:** результат `0 / 1,050` на фиксированном синтетическом наборе является регрессионным барьером CI, а не универсальным доказательством отсутствия утечек в произвольных документах.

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
