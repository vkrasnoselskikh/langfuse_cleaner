import sys
from types import SimpleNamespace

from langfuse_cleaner import bootstrap


def test_ssl_is_injected_before_cli_starts(monkeypatch) -> None:
    events: list[str] = []

    monkeypatch.setattr(
        bootstrap.truststore,
        "inject_into_ssl",
        lambda: events.append("inject"),
    )
    fake_cli = SimpleNamespace(main=lambda argv: events.append("cli") or 7)
    monkeypatch.setitem(sys.modules, "langfuse_cleaner.cli", fake_cli)

    result = bootstrap.main(["--help"])

    assert result == 7
    assert events == ["inject", "cli"]
