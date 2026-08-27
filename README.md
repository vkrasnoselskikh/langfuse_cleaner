# Langfuse Trace Cleaner

A small Python utility that finds Langfuse traces older than a configured retention period and deletes them through the Langfuse Public API.

The cleaner runs in **dry-run mode by default**. It only performs irreversible deletion when the `--execute` flag is provided.

## Features

- 90-day retention period by default, configurable through `.env` or CLI arguments.
- Safe dry-run mode.
- Server-side timestamp filtering and paginated trace discovery.
- Separate `tqdm` progress bars for discovery and deletion.
- Automatic retries for HTTP `429` and `5xx` responses.
- System certificate store support through `truststore`.
- Optional safety limit that prevents unexpectedly large deletion runs.

## Requirements

- Python 3.11 or newer.
- [uv](https://docs.astral.sh/uv/).
- A Langfuse project Public Key and Secret Key.

## Quick start

Install the project and development environment:

```bash
uv sync
```

Create the local configuration file:

```bash
cp .env.example .env
```

Add your Langfuse credentials to `.env`:

```dotenv
LANGFUSE_HOST=https://cloud.langfuse.com
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_RETENTION_DAYS=90
```

For a self-hosted deployment, set `LANGFUSE_HOST` to the URL of your Langfuse instance, for example `https://langfuse.example.com`.

## Usage

Run a dry-run first. This discovers expired traces without deleting anything:

```bash
uv run langfuse-cleaner
```

Delete the discovered traces:

```bash
uv run langfuse-cleaner --execute
```

The module entry point is also available:

```bash
uv run python -m langfuse_cleaner --execute
```

Override the retention period for a single run:

```bash
uv run langfuse-cleaner --days 120 --execute
```

Prevent deletion when the number of candidates is unexpectedly high:

```bash
uv run langfuse-cleaner --max-traces 5000 --execute
```

If more than 5,000 candidates are found, the command exits before deleting the first trace.

Disable progress bars when redirecting output to a log file:

```bash
uv run langfuse-cleaner --execute --no-progress
```

View all CLI options:

```bash
uv run langfuse-cleaner --help
```

## Configuration

| Environment variable | Default | Description |
| --- | --- | --- |
| `LANGFUSE_HOST` | `https://cloud.langfuse.com` | Langfuse Cloud or self-hosted base URL. |
| `LANGFUSE_PUBLIC_KEY` | Required | Langfuse project Public Key used as the Basic Auth username. |
| `LANGFUSE_SECRET_KEY` | Required | Langfuse project Secret Key used as the Basic Auth password. |
| `LANGFUSE_RETENTION_DAYS` | `90` | Delete traces strictly older than this number of days. |
| `LANGFUSE_PAGE_SIZE` | `100` | Number of traces requested per API page. |
| `LANGFUSE_TIMEOUT_SECONDS` | `30` | Timeout for each HTTP request. |

CLI arguments such as `--days` take precedence over their environment-file equivalents.

## Scheduled execution with cron

The following example runs the cleaner every day at 03:15. Replace both paths with the paths used on your system:

```cron
15 3 * * * /path/to/uv run --project /path/to/CleanerLangfuse langfuse-cleaner --execute --no-progress >> /path/to/CleanerLangfuse/cleaner.log 2>&1
```

Always run a manual dry-run and review its result before enabling scheduled deletion.

## Safety behavior

- `.env` is excluded from Git.
- A trace is eligible only when its `timestamp` is strictly earlier than the calculated cutoff.
- The complete snapshot of candidate IDs is collected before the first deletion. Deleting a trace therefore cannot shift pagination and cause other traces to be skipped.
- Duplicate trace IDs returned by the API are ignored.
- A trace that disappears between discovery and deletion is treated as already deleted, not as an error.
- A failure for one trace does not stop the remaining deletions, but the command returns a non-zero exit code.
- `truststore.inject_into_ssl()` runs before `requests` and `urllib3` are imported, so HTTPS uses the operating system certificate store.

## Langfuse compatibility

The cleaner uses these Basic Auth Public API endpoints:

- `GET /api/public/traces`
- `DELETE /api/public/traces/{traceId}`

In the current Langfuse Cloud OpenAPI specification, the trace-list endpoint is deprecated as part of the Langfuse v3-to-v4 transition and is scheduled for removal on November 16, 2026. The endpoint remains available on self-hosted Langfuse v3. After upgrading to Langfuse v4, the trace discovery implementation will need to be migrated to the supported observations API.

## Development

Install the project with development dependencies:

```bash
uv sync --extra dev
```

Run the test suite:

```bash
uv run pytest
```

Run linting and formatting checks:

```bash
uv run ruff check .
uv run ruff format --check .
```
