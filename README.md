# Salmon — Private Context Engine & NDA AI Privacy Gateway

Локальный слой корпоративных знаний и шлюз приватности между документами компании и внешними LLM-провайдерами, позволяющий работать с ИИ в рамках изолированных NDA-пространств без бесконтрольной передачи чувствительных данных. Локальный редактор обезличивания PDF, фото и видео **Redactor**, исходники, сценарии сборки и тестовые файлы находятся в [outputs/redactor](outputs/redactor). [Карта работ](outputs/product-roadmap.docx) · [Видение и roadmap](docs/SALMON_VISION_ROADMAP.md) · [Модель угроз](docs/THREAT_MODEL.md)

## Архитектура NDA Space & AI Privacy Gateway

- **Изолированные пространства (`nda_workspaces`):** отдельные клиентские дела со своей политикой раскрытия (`STRICT_NDA`, `STANDARD_PII`, `LOCAL_ONLY`), версионированием политик (`nda_policy_history`), зашифрованным словарём NDA-терминов и Workspace ACL на поиске, SQL (`TEMP VIEW` + `set_authorizer`), экспорте и расшифровке псевдонимов.
- **Шифрование и контроль доступа:** `AES-256-GCM` + `HMAC-SHA256` blind index, конверт ключа DPAPI/PBKDF2, блокировка ключа в ОЗУ (`423`), ротация мастер-ключа, зашифрованные бэкапы, одноразовые download-тикеты, CSRF-проверка `Origin`, строгий режим `REDACTOR_SECURE_DEFAULTS=1` и неизменяемая цепочка аудита `SHA-256`.
- **Инспекция и роутинг запросов:** детерминированные валидаторы (ИНН/Org.nr/IBAN/карты/email/договоры) + хук локальной модели **Salmon LoRA 4B**, двухпроходная проверка исходящего JSON, ручное подтверждение по хешу `SHA-256`, глобальный egress-режим (`STRICT_ALLOWLIST` / `LOCAL_ONLY`), единый роутер (`local`, `mock`, `openai_compatible`, `gemini_openai`, `anthropic`) и сравнение провайдеров (`/api/gateway/compare`).
- **Локальный OpenAI-совместимый прокси:** `POST /v1/chat/completions` (JSON + SSE) с авторизацией `Bearer slmn_...`, проверкой цитируемых `[Source #N]`, точными локальными `Decimal`-расчётами в Foundry и локальной расшифровкой псевдонимов только внутри разрешённого пространства.
- **Честные ограничения:** система снижает риск утечки идентификаторов и поддерживает полностью локальный режим `LOCAL_ONLY`, но не гарантирует абсолютную анонимность или автоматическое юридическое соблюдение любого NDA/GDPR; подробности и известные ограничения (CPython RAM, SSD wear leveling, косвенная идентификация) описаны в [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Проверка и бенчмарки (CI)

```bash
python3 -B evaluation/run_ci.py
```

Прогон выполняет проверку синтаксиса `outputs/redactor/app.js`, наборы `verify_security.py`, `verify_hub.py`, `verify_foundry.py`, `verify_gateway.py`, модульные тесты `evaluation/test_*.py`, adversarial-бенчмарк [evaluation/gateway_leakage_bench.py](evaluation/gateway_leakage_bench.py) (1 050 проверок утечек) и сквозной пилот [evaluation/pilot_e2e_bench.py](evaluation/pilot_e2e_bench.py) (1 000 документов, 2 пространства, 100 вопросов). Отчёты сохраняются в `evaluation/results/gateway-leakage-1000.{json,md}` и `evaluation/results/pilot-e2e-1000.{json,md}`.

## Рабочие веса

Переносимая сборка использует **Salmon LoRA 4B v4**. Репозиторий содержит её GGUF в двух частях Git LFS, исходный обучаемый адаптер PEFT, токенизатор и протокол обучения. SHA-256 GGUF — `94af1faeffd21caeb806ec5c754682c9f5c0687cc219f46e6d0ea41fbd9891f3`. Сборщик проверяет GGUF и файлы адаптера, запускатель сверяет GGUF перед запуском модели. [Манифест весов](weights/salmon-4b.json) · [Адаптер](weights/salmon-4b/adapter)

```powershell
git lfs install
git lfs pull
python weights/restore.py --model salmon-4b
```

Скрипт проверяет SHA-256 каждой части и итогового файла в `work/models`. Для воспроизведения предыдущего пилота с DeepSeek 8B используйте `python weights/restore.py --model deepseek`. [Манифест DeepSeek](weights/manifest.json)

## Доработка модели

Для продолжения обучения Salmon загрузите базовый Qwen3-4B и адаптер `weights/salmon-4b/adapter`. Три SHA-256 исходных шардов записаны в протоколе. [Протокол](weights/salmon-4b/training.json) · [Обучение, экспорт и проверка в офлайн-VM](training/README.md)

## Запуск и сборка

Установите зависимости Python 3.12, распакуйте llama.cpp и FFmpeg из ссылок в инструкции проекта. OCR-языки и ONNX-детекторы лежат в `work`. Для запуска из исходников используйте `outputs/redactor/start.cmd`. Для переносимой сборки выполните `python outputs/redactor/package_windows.py`. Сборщик использует распакованный FFmpeg и исходный архив `work/ffmpeg-essentials.zip` для включения лицензии. [Инструкция проекта](outputs/redactor/README.md), [состав проверенной сборки](docs/portable-build/THIRD_PARTY.txt)

## Пилот

- [Пилотный набор A/B](outputs/redactor/pilot/README.md)
- [Синтетический 2-workspace пилот для норвежской бухгалтерии](outputs/redactor/pilot/nda-pilot/README.md)
- [Сложные PDF и фото](outputs/redactor/pilot/Challenges/README.md)
- [Автоматический прогон шести исходных файлов](outputs/pilot-offline-automatic/Отчёт.md)
- [Salmon LoRA v4, восемь автоматических экспортов и сравнение трёх моделей на 1000 документах](evaluation/results/salmon-v4/README.md)
- [Предыдущая проверка восьми сложных исходников](outputs/pilot-ocr-challenges-label/Отчёт.md)

## Самодиагностика, CLI и аудит лицензий

```bash
python3 -B tools/license_audit.py --check
PYTHONPATH=outputs/redactor python3 -B outputs/redactor/diagnose.py
PYTHONPATH=outputs/redactor python3 -B outputs/redactor/salmon_cli.py pilot-rehearsal
```

Минимальный офлайн-CLI [salmon_cli.py](outputs/redactor/salmon_cli.py) поддерживает `diagnose`, `redact-pdf`, `gateway-prepare` и `pilot-rehearsal` (отчёты без PII). Матрица лицензий зависимостей (ожидает решения владельца, `PENDING_DEPENDENCY_AUDIT`): [DEPENDENCY_LICENSE_AUDIT.md](docs/architecture/DEPENDENCY_LICENSE_AUDIT.md).
