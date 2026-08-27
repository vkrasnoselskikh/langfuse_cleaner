from datetime import UTC, datetime

import pytest

import langfuse_cleaner.cleaner as cleaner_module
from langfuse_cleaner.cleaner import TraceCleaner, parse_langfuse_timestamp
from langfuse_cleaner.client import LangfuseApiError, TraceSummary


class FakeClient:
    def __init__(self, traces: list[TraceSummary], missing: set[str] | None = None) -> None:
        self.traces = traces
        self.missing = missing or set()
        self.cutoffs: list[datetime] = []
        self.deleted: list[str] = []

    def iter_traces_older_than(self, cutoff: datetime):
        self.cutoffs.append(cutoff)
        yield from self.traces

    def delete_trace(self, trace_id: str) -> bool:
        self.deleted.append(trace_id)
        return trace_id not in self.missing


NOW = datetime(2026, 8, 27, 12, 0, tzinfo=UTC)


def test_dry_run_does_not_delete() -> None:
    client = FakeClient([TraceSummary("old", "2026-05-01T00:00:00Z")])

    report = TraceCleaner(client, retention_days=90).run(now=NOW)

    assert report.candidates == 1
    assert report.deleted == 0
    assert client.deleted == []
    assert client.cutoffs == [datetime(2026, 5, 29, 12, 0, tzinfo=UTC)]


def test_execute_deletes_only_strictly_expired_and_deduplicates() -> None:
    client = FakeClient(
        [
            TraceSummary("old", "2026-05-01T00:00:00+00:00"),
            TraceSummary("old", "2026-05-01T00:00:00+00:00"),
            TraceSummary("boundary", "2026-05-29T12:00:00Z"),
            TraceSummary("new", "2026-06-01T00:00:00Z"),
        ]
    )

    report = TraceCleaner(client, retention_days=90).run(execute=True, now=NOW)

    assert report.candidates == 1
    assert report.deleted == 1
    assert report.skipped_not_expired == 2
    assert client.deleted == ["old"]


def test_missing_trace_is_not_a_failure() -> None:
    client = FakeClient([TraceSummary("gone", "2026-01-01T00:00:00Z")], missing={"gone"})

    report = TraceCleaner(client, retention_days=90).run(execute=True, now=NOW)

    assert report.already_missing == 1
    assert report.failures == []


def test_max_traces_aborts_before_deletion() -> None:
    client = FakeClient(
        [
            TraceSummary("one", "2026-01-01T00:00:00Z"),
            TraceSummary("two", "2026-01-02T00:00:00Z"),
        ]
    )

    with pytest.raises(RuntimeError, match="превышает"):
        TraceCleaner(client).run(execute=True, max_traces=1, now=NOW)

    assert client.deleted == []


def test_timestamp_without_timezone_is_rejected() -> None:
    with pytest.raises(LangfuseApiError, match="часовой пояс"):
        parse_langfuse_timestamp("2026-01-01T00:00:00")


def test_progress_wraps_scan_and_delete(monkeypatch) -> None:
    progress_calls: list[dict] = []

    def fake_tqdm(iterable, **kwargs):
        progress_calls.append(kwargs)
        return iterable

    monkeypatch.setattr(cleaner_module, "tqdm", fake_tqdm)
    client = FakeClient([TraceSummary("old", "2026-01-01T00:00:00Z")])

    TraceCleaner(client).run(execute=True, now=NOW, show_progress=True)

    assert [call["desc"] for call in progress_calls] == [
        "Поиск старых traces",
        "Удаление traces",
    ]
    assert progress_calls[0]["disable"] is False
    assert progress_calls[1]["total"] == 1
