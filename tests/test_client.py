from datetime import UTC, datetime

import pytest

from langfuse_cleaner.client import LangfuseApiError, LangfuseClient


class FakeResponse:
    def __init__(self, status_code: int, payload=None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, get_responses=None, delete_responses=None) -> None:
        self.get_responses = list(get_responses or [])
        self.delete_responses = list(delete_responses or [])
        self.get_calls = []
        self.delete_calls = []

    def get(self, url, **kwargs):
        self.get_calls.append((url, kwargs))
        return self.get_responses.pop(0)

    def delete(self, url, **kwargs):
        self.delete_calls.append((url, kwargs))
        return self.delete_responses.pop(0)


def test_iterates_all_pages_with_server_side_cutoff() -> None:
    session = FakeSession(
        get_responses=[
            FakeResponse(
                200,
                {
                    "data": [{"id": "a", "timestamp": "2025-01-01T00:00:00Z"}],
                    "meta": {"page": 1, "limit": 1, "totalItems": 2, "totalPages": 2},
                },
            ),
            FakeResponse(
                200,
                {
                    "data": [{"id": "b", "timestamp": "2025-01-02T00:00:00Z"}],
                    "meta": {"page": 2, "limit": 1, "totalItems": 2, "totalPages": 2},
                },
            ),
        ]
    )
    client = LangfuseClient("https://example.test", "pk", "sk", page_size=1, session=session)

    traces = list(client.iter_traces_older_than(datetime(2026, 1, 1, tzinfo=UTC)))

    assert [trace.id for trace in traces] == ["a", "b"]
    first_params = session.get_calls[0][1]["params"]
    assert first_params == {
        "page": 1,
        "limit": 1,
        "toTimestamp": "2026-01-01T00:00:00Z",
        "orderBy": "timestamp.asc",
        "fields": "core",
    }
    assert session.get_calls[1][1]["params"]["page"] == 2


def test_delete_url_encodes_trace_id_and_accepts_404() -> None:
    session = FakeSession(delete_responses=[FakeResponse(404)])
    client = LangfuseClient("https://example.test/", "pk", "sk", session=session)

    deleted = client.delete_trace("trace/with slash")

    assert deleted is False
    assert session.delete_calls[0][0].endswith("/trace%2Fwith%20slash")


def test_api_error_contains_status_and_body() -> None:
    session = FakeSession(get_responses=[FakeResponse(401, text="Unauthorized")])
    client = LangfuseClient("https://example.test", "pk", "bad", session=session)

    with pytest.raises(LangfuseApiError, match="HTTP 401: Unauthorized"):
        list(client.iter_traces_older_than(datetime(2026, 1, 1, tzinfo=UTC)))
