# Langfuse Trace Cleaner

Небольшая утилита на Python, которая находит трейсы Langfuse старше заданного срока и удаляет их через Public API.

По умолчанию включён безопасный режим **dry-run**: программа только показывает, сколько трейсов найдено. Реальное удаление начинается только с флагом `--execute`.

## Требования

- Python 3.11+
- Public Key и Secret Key проекта Langfuse

## Установка

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
```

Заполните `.env`:

```dotenv
LANGFUSE_HOST=https://cloud.langfuse.com
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_RETENTION_DAYS=90
```

Для self-hosted установки укажите адрес своего экземпляра, например `https://langfuse.example.com`.

## Запуск

Сначала проверьте список без удаления:

```bash
langfuse-cleaner
```

Эквивалентный запуск без установленной консольной команды:

```bash
python -m langfuse_cleaner
```

Удалите найденные трейсы:

```bash
langfuse-cleaner --execute
```

Во время работы отображаются два progress bar: поиск старых трейсов и удаление.
Если вывод направляется в cron-лог, индикаторы можно отключить:

```bash
langfuse-cleaner --execute --no-progress
```

Переопределить срок хранения для одного запуска:

```bash
langfuse-cleaner --days 120 --execute
```

Ограничить максимально допустимое число удалений за один запуск:

```bash
langfuse-cleaner --max-traces 5000 --execute
```

Если кандидатов окажется больше, программа завершится до первого удаления.

## Периодический запуск через cron

Например, ежедневно в 03:15:

```cron
15 3 * * * cd /path/to/CleanerLangfuse && /path/to/CleanerLangfuse/.venv/bin/langfuse-cleaner --execute >> cleaner.log 2>&1
```

## Безопасность

- Файл `.env` исключён из Git.
- Удаляются только трейсы с `timestamp` строго меньше рассчитанной границы.
- Сначала загружается полный снимок ID, и только потом начинается удаление. Поэтому удаление не сдвигает постраничную выдачу.
- Сетевые ошибки `429` и `5xx` автоматически повторяются с задержкой.
- Поиск и удаление отображаются отдельными progress bar через `tqdm`.
- HTTPS использует системное хранилище сертификатов через `truststore`;
  инъекция в `ssl` выполняется до импорта `requests/urllib3`.
- Ошибка удаления одного трейса не останавливает обработку остальных; команда возвращает ненулевой код.

## Совместимость Langfuse

Утилита использует `GET /api/public/traces` и `DELETE /api/public/traces/{traceId}` с Basic Auth. В актуальной OpenAPI-схеме Langfuse Cloud endpoint чтения traces помечен как deprecated для перехода с v3 на v4 и заявлен к удалению 16 ноября 2026 года. Для self-hosted v3 он продолжает работать; после обновления до v4 потребуется заменить механизм получения списка trace ID.

## Тесты

```bash
pip install -e '.[dev]'
pytest
```
