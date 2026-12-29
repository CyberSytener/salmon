# Community Pack Contract (`Salmon Pack v1`)

Реализация: [`outputs/redactor/salmon_packs.py`](../../outputs/redactor/salmon_packs.py).  
Встроенные пакеты: [`packs/`](../../packs/README.md).

## Назначение
Расширение поддержки стран, языков, отраслей и типов документов **без переобучения нейросетей** и без выполнения произвольного кода.

## Обязательные поля схемы `1.0`
- `schemaVersion`: `"1.0"`
- `id`, `version` (semver), `name`
- `origin`: `"COMMUNITY"` | `"VERIFIED"` | `"SALMON_VERIFIED"`
- `license` (временно `"PENDING_DEPENDENCY_AUDIT"` до завершения аудита зависимостей и решения владельца проекта)
- `countries`, `languages`, `industries`, `applicability` (`anyMarkers`)
- `rules[]`: `id`, `category`, `labels`, `pattern`, `validator` (allowlist), `spatialDirections` (`inline`/`right`/`left`/`below`/`above`), `contextTerms`, `allowedDetectors`, `reviewOnly`, `suggestRecovery`, `description`
- `tests`: непустые массивы `positive` и `negative`

## Запреты (fail-closed)
Пакет **отклоняется**, если содержит любой запрещённый ключ (`code`, `exec`, `eval`, `python`, `script`, `allowExport`, `disableMandatory`, `removeMandatory`, `overridePolicy`, `network`, `url`, `workspaces`, `sql`), небезопасные regex (вложенные квантификаторы, обратные ссылки, lookarounds), превышает лимиты или не проходит встроенные/независимые тесты.

## Лимиты
- Размер пакета: `262 144` байт
- Правил на пакет: `64`
- Длина шаблона: `256` символов
- Подписей на правило: `32`
- Операций на документ: `10 000`
- Время выполнения: `150 мс`
- Находок на документ: `500`

## Подпись происхождения (`Ed25519`)
Цифровая подпись над каноническим JSON (`sort_keys=True`) удостоверяет **только происхождение** (`signatureProvenanceOnly: true`), но сама по себе **не доказывает** корректность правил.

## Совместимость с Presidio
`import_presidio_recognizer()` безопасно конвертирует декларативные JSON/упрощённые YAML-описания шаблонов Presidio в формат `Salmon Pack v1` с последующей обязательной валидацией и тестами.
