from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from tqdm import tqdm

from .client import LangfuseApiError, LangfuseClient, TraceSummary


@dataclass(slots=True)
class CleanupReport:
    cutoff: datetime
    candidates: int = 0
    deleted: int = 0
    already_missing: int = 0
    skipped_not_expired: int = 0
    failures: list[tuple[str, str]] = field(default_factory=list)


def parse_langfuse_timestamp(value: str) -> datetime:
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise LangfuseApiError(f"Некорректный timestamp у trace: {value!r}") from exc
    if parsed.tzinfo is None:
        raise LangfuseApiError(f"Timestamp trace не содержит часовой пояс: {value!r}")
    return parsed.astimezone(UTC)


class TraceCleaner:
    def __init__(self, client: LangfuseClient, retention_days: int = 90) -> None:
        if retention_days <= 0:
            raise ValueError("retention_days должен быть больше нуля")
        self.client = client
        self.retention_days = retention_days

    def run(
        self,
        *,
        execute: bool = False,
        max_traces: int | None = None,
        now: datetime | None = None,
        show_progress: bool = False,
    ) -> CleanupReport:
        current_time = now or datetime.now(UTC)
        if current_time.tzinfo is None:
            raise ValueError("now должен содержать часовой пояс")
        cutoff = current_time.astimezone(UTC) - timedelta(days=self.retention_days)
        report = CleanupReport(cutoff=cutoff)

        # Полностью читаем snapshot до первого DELETE: иначе страницы сдвинутся.
        candidates: list[TraceSummary] = []
        seen_ids: set[str] = set()
        traces = tqdm(
            self.client.iter_traces_older_than(cutoff),
            desc="Поиск старых traces",
            unit="trace",
            dynamic_ncols=True,
            disable=not show_progress,
        )
        for trace in traces:
            if trace.id in seen_ids:
                continue
            seen_ids.add(trace.id)
            if parse_langfuse_timestamp(trace.timestamp) >= cutoff:
                report.skipped_not_expired += 1
                continue
            candidates.append(trace)

        report.candidates = len(candidates)
        if max_traces is not None and report.candidates > max_traces:
            raise RuntimeError(
                f"Найдено {report.candidates} traces, что превышает --max-traces={max_traces}. "
                "Удаление не начато."
            )
        if not execute:
            return report

        traces_to_delete = tqdm(
            candidates,
            desc="Удаление traces",
            unit="trace",
            total=len(candidates),
            dynamic_ncols=True,
            disable=not show_progress,
        )
        for trace in traces_to_delete:
            try:
                if self.client.delete_trace(trace.id):
                    report.deleted += 1
                else:
                    report.already_missing += 1
            except LangfuseApiError as exc:
                report.failures.append((trace.id, str(exc)))
        return report
