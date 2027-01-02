# Salmon — Unassisted Detection Quality Evaluation (Zero Mock Hints)

- **Test class:** `detection_quality_unassisted` (`mockModelUsed=False`, `measuresDetectionRecall=True`)
- **Detector mode:** `RULES_AND_PACKS_ONLY_NO_MODEL` (`realLocalModelAvailable=False`)
- **Sealed prediction SHA-256:** `2a8e3f6e722eb9db375ebcf361a8128f18525eeb97330b862bb5b041caac4362`
- **Strict 100% dark-ink recall:** `75.00%` (12/16)
- **Substantial (≥98% dark-ink) recall:** `81.25%` (13/16, OCR edge partials: `1`)
- **Pixel-verified PDF exports:** `True`

| Stratum | Targets | Strict 100% Ink | ≥98% Ink | OCR Edge Partial | Missed |
|---|---:|---:|---:|---:|---:|
| `spatial_label` | 2 | 1 | 2 | 1 | 0 |
| `structured_checksum` | 8 | 8 | 8 | 0 | 0 |
| `structured_contact` | 3 | 3 | 3 | 0 | 0 |
| `unlabelled_context` | 3 | 0 | 0 | 0 | 3 |

> **Граница интерпретации:** этот тест никогда не передаёт детектору список секретов (`contextual_secrets`) или `mock_local_model` и проверяет реальные тёмные пиксели (`gray < 150`) на повторно открытом PDF. Без запущенной локальной GGUF-модели (`RULES_AND_PACKS_ONLY_NO_MODEL`) неразмеченные ФИО и адреса в свободном тексте (`unlabelled_context`) ожидаемо остаются пропусками (`missed > 0`), а возможные 1–2 px краевые выступы глифов при OCR фиксируются отдельно в `OCR Edge Partial`.
