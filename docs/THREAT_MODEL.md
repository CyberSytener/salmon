# Salmon Threat Model & Channel Inventory (SAL-001)

**Версия:** 1.0 · 25 декабря 2026 г.  
**Область действия:** `outputs/redactor/` (локальный сервер, хранилище SQLite + AES-256-GCM Vault, Foundry, NDA Space & AI Privacy Gateway, OpenAI-совместимый прокси `/v1/*`, UI).

## 1. Архитектура и границы доверия

```mermaid
flowchart LR
  User["Локальный оператор / UI (CSP script-src 'self')"] -->|"X-Redactor: local + Origin check"| Server["HTTP Server (127.0.0.1)"]
  ExtClient["OpenAI SDK / Агент"] -->|"Authorization: Bearer slmn_..."| Server
  Server --> Auth["RBAC + Workspace/Matter ACL"]
  Auth --> Vault["CryptoVault (AES-256-GCM + HMAC-SHA256)"]
  Auth --> Hub["KnowledgeHub + SQLite/FTS5 (sanitized only)"]
  Auth --> Foundry["FoundryEngine (RO SQL + TEMP VIEW ACL + Decimal)"]
  Auth --> Gateway["NDAGateway (4-Layer Detection + 2nd-Pass Inspector)"]
  Gateway --> LocalLLM["Local llama.cpp (127.0.0.1 loopback)"]
  Gateway --> Router["ProviderRouter (HTTPS + Allowlist + NoRedirect)"]
  Router --> CloudLLM["External LLM (openai_compatible / gemini_openai / anthropic)"]
  Router --> Audit["gateway_audit_log (SHA-256 hash chain)"]
```

**Границы доверия:**
1. **Внутренний контур (Trusted Local):** процесс Salmon на `127.0.0.1`, расшифрованный `DEK` в ОЗУ (до вызова `LOCK`), `source_blobs` и `SLM1$` поля.
2. **Детерминированный деперсонализированный контур (`DECLASSIFIED`):** `sanitized_text`, `chunks_fts`, `domain_objects.sanitized_props_json`, пакеты `.zip` и CSV-экспорты, доступные ролям `CONTRACTOR` / `AUDITOR`.
3. **Недоверенный внешний контур (Untrusted):** провайдеры облачных LLM (`openai_compatible`, `gemini_openai`, `anthropic`), загружаемые документы (могут содержать prompt injection), ответы моделей, внешние веб-URL, IMAP и реестры.

## 2. Матрица ролей (RBAC) и изоляции пространств (Workspace ACL)

| Роль | `read:declassified` | `read:classified` | `ingest` / `verify` | `sql:classified` | `lineage:read` | `rbac:manage` / `vault:manage` | Доступ к NDA-пространству |
|---|---|---|---|---|---|---|---|
| `ADMIN` | Да | Да | Да | Да | Да | Да | Все (или по явным `rbac_workspace_grants`) |
| `ANALYST` | Да | Да | Да | Да | Да | Нет | Только назначенные `grants` (или `default`) |
| `AUDITOR` | Да | Нет | Нет | Нет | Да | Нет | Только назначенные `grants` (или `default`) |
| `CONTRACTOR` | Да | Нет | Нет | Нет | Нет | Нет | Только назначенные `grants` (или `default`) |

**Secure defaults:** при запуске с переменной окружения `REDACTOR_SECURE_DEFAULTS=1` анонимная роль устанавливается в `NONE` (без Bearer-токена все защищённые API возвращают `HTTP 401`).

## 3. Инвентаризация каналов (14 критических путей)

| # | Канал | Потенциальная угроза | Реализованный контроль | Проверка |
|---|---|---|---|---|
| 1 | `POST /api/gateway/prepare` | Утечка новых ПДн/NDA-терминов из вопроса, имен файлов, метаданных, устаревших ревизий | Fail-closed Vault (`423`), 4-слойный детектор (правила + юрлица/ИНН/Org.nr/FNR/договоры + словарь NDA + локальная LLM), удаление имён файлов, фильтр `is_current=1`, 2nd-pass инспекция сериализованного JSON | `verify_gateway.py`, `gateway_leakage_bench.py` |
| 2 | `POST /api/gateway/execute` | Подмена пакета после одобрения, отправка при `DENY` или `LOCAL_ONLY` | Привязка к `SHA-256` (`approvedPayloadHash`, иначе `HTTP 409`), повторная сверка хеша прямо перед отправкой, жёсткая блокировка `DENY`/`LOCAL_ONLY` | `verify_gateway.py` |
| 3 | `POST /v1/chat/completions`, `GET /v1/models` | Обход `X-Redactor`, анонимный вызов, утечка в истории сообщений | Обязательный `Authorization: Bearer slmn_...` без `X-Redactor: local`, проверка `Origin`/`Host`, санитизация всех `messages` и системных вставок, scoped-расшифровка только при `read:classified` | `verify_gateway.py`, `gateway_leakage_bench.py` |
| 4 | Внешний egress LLM (`openai_compatible`, `gemini_openai`, `anthropic`) | HTTP без TLS, чужие хосты, 302-редирект, утечка в `LOCAL_ONLY` режиме | Только HTTPS (кроме loopback для тестов), точный `allowedHosts`, `NoRedirectHandler`, лимит размера, таймаут, глобальный `egress_mode=LOCAL_ONLY`, API-ключ в `AES-256-GCM` | `verify_gateway.py` |
| 5 | `POST /api/hub/cloud-bridge` | Fail-open при заблокированном Vault, утечка новых ПДн | Обязательный `_require_unlocked()` (`HTTP 423`), скан новых ПДн в вопросе, workspace ACL | `verify_hub.py`, `verify_gateway.py` |
| 6 | `POST /api/hub/sql` | Чтение чужого workspace через `main.sources` / `chunks_fts`, SQL-инъекция, мутация БД | `PRAGMA query_only=ON`, C-level `set_authorizer`, `TEMP VIEW` проекция по `workspace_id`, запрет прямого чтения `main.<scoped>` и `chunks_fts`, сокрытие секретных колонок (`SENSITIVE_SQL_COLUMNS`) | `verify_gateway.py`, `verify_security.py` |
| 7 | `POST /api/hub/search`, `POST /api/hub/v1/context` | Кросс-клиентская выдача, попадание `SUPERSEDED` версий | Фильтр `s.workspace_id=?` и `s.is_current=1` до ранжирования и выдачи, `hub_ws_auth` | `verify_gateway.py`, `pilot_e2e_bench.py` |
| 8 | `GET /api/hub/packet`, `/dataset/*`, `/security/backup` | Передача долгоживущего Bearer-токена в query string URL | Одноразовые 60-секундные тикеты `?ticket=...` (`/api/hub/security/ticket`), фильтрация по `workspace_id`, очистка бинарников | `verify_gateway.py`, `verify_security.py` |
| 9 | `POST /api/hub/ingest-url`, `ingest-imap`, webhooks, внешние реестры | SSRF и обход `LOCAL_ONLY` | `check_external_egress` перед каждым сетевым вызовом + SSRF-блокировка приватных/loopback IP | `verify_hub.py`, `verify_gateway.py` |
| 10 | SQLite / WAL / FTS5 / `source_blobs` / `domain_objects` | Открытые ПДн/NDA-термины/API-ключи на диске, регрессия при слиянии MDM | `AES-256-GCM` + `HMAC-SHA256`, `nda_custom_terms` применяются при инжесте, объединение словаря замен из всех источников `domain_object_sources` при слиянии `Counterparty` | `verify_gateway.py`, `verify_security.py` |
| 11 | `gateway_audit_log` и `audit_log` | Подмена или удаление записей аудита, утечка секретов в логи | Hash-chain `SHA-256` (`prev_hash -> entry_hash`), проверка `verify_audit_chain()`, запрет записи сырых секретов и API-ключей | `verify_gateway.py` |
| 12 | Ответы моделей и документы (prompt injection) | Выдуманные ссылки, исполнение HTML/JS, подмена политик | Строгая CSP (`script-src 'self'`, `textContent` в UI), верификация цитат `[Source #N]`, флаг `promptInjectionFlagged`, отсутствие инструментов/tool-calling у внешних LLM | `verify_gateway.py` |
| 13 | Буфер обмена / браузерный UI | Кликджекинг, CSRF, кеширование чувствительных ответов | `Cache-Control: no-store`, `frame-ancestors 'none'`, проверка `Origin` и `X-Redactor: local`, отсутствие inline JS | `server.py`, `verify_gateway.py` |
| 14 | Жизненный цикл ключей, удаление, резервное копирование | Компрометация мастер-ключа, «мёртвые» данные в удалённом документе | Ротация мастер-ключа (`rotate_master_key` с перешифровкой `SLM1$`/`SLMB1` и пересчётом `HMAC-SHA256` + `VACUUM`), каскадное удаление `delete_source` + checkpoint, зашифрованный бэкап `.zip` с SHA-256 манифестом | `verify_gateway.py` |

## 4. Известные ограничения и честные оговорки

- **Очистка ОЗУ в CPython:** `vault.lock()` зануляет ссылки Python на ключи, но интерпретатор не гарантирует мгновенного физического затирания всех промежуточных строковых буферов в куче или swap.
- **Остаточный риск псевдонимизации:** редкие факты, уникальные суммы или стиль текста могут косвенно раскрывать контрагента даже без имени/ИНН. Для договоров с абсолютным запретом облачной обработки используйте режим **`LOCAL_ONLY`**.
- **Полнота детекции ML:** бенчмарк на 1 050 adversarial-кейсах подтверждает `0` запрещённых раскрытий на зафиксированном наборе, но не является математическим доказательством для произвольных неструктурированных документов без ручной проверки `SHA-256`.
- **Удаление на SSD:** `PRAGMA secure_delete=ON` + `VACUUM` + `wal_checkpoint(TRUNCATE)` очищают страницы SQLite, но wear-leveling контроллера SSD и системные бэкапы ОС требуют полнодискового шифрования (BitLocker / FileVault / LUKS).
