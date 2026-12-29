# Evidence Contract (`outputs/redactor/evidence_contract.py`)

**Версия контракта:** `1.0`

Единый внутренний контракт свидетельств для Document Redactor и NDA Privacy Gateway.

## Разделение сущностей
1. **`Evidence`** — факт обнаружения кандидата и гипотеза о категории (`candidate_id`, `detector_id`, `detector_version`, `source_id`, `dependency_group`, `workspace_id`, `document_id`, `page`, `region`, `category`, `text_span`, `bounding_box`, `confidence`, `confidence_calibrated`, `format_valid`, `checksum_valid`, `context_support`, `geometry_support`, `dictionary_support`, `mandatory`, `review_only`, `conflict_flags`, `provenance`, `processing_cost_ms`, `ui_state`).
2. **`MaskDecision`** — решение политики/арбитра (`MASK` | `REVIEW` | `IGNORE`, `mandatory`, `policy_version`, `reason_codes`, `supporting_evidence_ids`).
3. **`UserResolution`** — явное действие пользователя (`CONFIRMED` | `REJECTED` | `EDITED` | `DIFFERENT_PEOPLE`), привязанное к `workspace_id`.
4. **`VerificationRecord`** — независимый результат проверки (`pdf_export` | `outbound_payload` | `sse_stream`).

## Инварианты
- `confidence_calibrated` по умолчанию равен `None`: сырые оценки разных детекторов **запрещено** трактовать как сопоставимые вероятности.
- Все детекторы, работающие поверх одного прохода OCR, получают общий `dependency_group` (например, `ocr:tesseract:rus+eng+nor`).
- `to_safe_log()` и `to_ui_meta()` **никогда** не содержат исходного текста, ФИО, адресов, токенов или имён файлов.
- `merge_evidence()` детерминирован и консервативен:
  - `mandatory=True` наследуется группой и не может быть снят или понижен;
  - расхождение категорий выставляет `CATEGORY_CONFLICT` и переводит необязательную группу в `REVIEW_REQUIRED`;
  - пересечение нескольких OCR-детекторов из одной группы выставляет `SHARED_OCR_DEPENDENCY`;
  - автоматическое отклонение кандидата по одной подписи запрещено.

## Адаптеры
`adapt_rule_finding`, `adapt_dictionary_finding`, `adapt_spatial_finding`, `adapt_indirect_finding`, `adapt_pack_finding`, `adapt_model_finding`, `adapt_gateway_span`, `adapt_finding_auto`.
