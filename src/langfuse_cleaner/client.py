from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


class LangfuseApiError(RuntimeError):
    """Raised when Langfuse returns an invalid response or a request fails."""


@dataclass(frozen=True, slots=True)
class TraceSummary:
    id: str
    timestamp: str
    name: str | None = None


def _build_session(public_key: str, secret_key: str) -> requests.Session:
    retry = Retry(
        total=5,
        connect=5,
        read=5,
        status=5,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET", "DELETE"}),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session = requests.Session()
    session.auth = (public_key, secret_key)
    session.headers.update(
        {
            "Accept": "application/json",
            "User-Agent": "langfuse-trace-cleaner/0.1.0",
        }
    )
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


class LangfuseClient:
    def __init__(
        self,
        host: str,
        public_key: str,
        secret_key: str,
        *,
        page_size: int = 100,
        timeout_seconds: float = 30.0,
        session: Any | None = None,
    ) -> None:
        self.host = host.rstrip("/")
        self.page_size = page_size
        self.timeout_seconds = timeout_seconds
        self.session = session or _build_session(public_key, secret_key)

    def iter_traces_older_than(self, cutoff: datetime) -> Iterator[TraceSummary]:
        page = 1
        cutoff_iso = cutoff.isoformat().replace("+00:00", "Z")

        while True:
            payload = self._get_json(
                "/api/public/traces",
                params={
                    "page": page,
                    "limit": self.page_size,
                    "toTimestamp": cutoff_iso,
                    "orderBy": "timestamp.asc",
                    "fields": "core",
                },
            )
            data = payload.get("data")
            meta = payload.get("meta")
            if not isinstance(data, list) or not isinstance(meta, dict):
                raise LangfuseApiError("Langfuse returned a response without valid data/meta")

            for item in data:
                if not isinstance(item, dict):
                    raise LangfuseApiError("Langfuse returned an invalid trace item")
                trace_id = item.get("id")
                timestamp = item.get("timestamp")
                if not isinstance(trace_id, str) or not isinstance(timestamp, str):
                    raise LangfuseApiError("Trace is missing a string id or timestamp")
                name = item.get("name")
                yield TraceSummary(
                    id=trace_id,
                    timestamp=timestamp,
                    name=name if isinstance(name, str) else None,
                )

            total_pages = meta.get("totalPages")
            if not isinstance(total_pages, int):
                raise LangfuseApiError("Langfuse did not return meta.totalPages")
            if page >= total_pages or not data:
                break
            page += 1

    def delete_trace(self, trace_id: str) -> bool:
        url = f"{self.host}/api/public/traces/{quote(trace_id, safe='')}"
        try:
            response = self.session.delete(url, timeout=self.timeout_seconds)
        except requests.RequestException as exc:
            raise LangfuseApiError(f"Network error while deleting trace {trace_id}: {exc}") from exc

        if response.status_code == 404:
            return False
        self._raise_for_status(response, context=f"deleting trace {trace_id}")
        return True

    def _get_json(self, path: str, *, params: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.host}{path}"
        try:
            response = self.session.get(url, params=params, timeout=self.timeout_seconds)
        except requests.RequestException as exc:
            raise LangfuseApiError(f"Network error while requesting {path}: {exc}") from exc
        self._raise_for_status(response, context=f"requesting {path}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise LangfuseApiError("Langfuse returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise LangfuseApiError("Langfuse returned JSON of an unexpected type")
        return payload

    @staticmethod
    def _raise_for_status(response: Any, *, context: str) -> None:
        if 200 <= response.status_code < 300:
            return
        body = getattr(response, "text", "")[:500]
        raise LangfuseApiError(f"Langfuse API: {context}, HTTP {response.status_code}: {body}")
