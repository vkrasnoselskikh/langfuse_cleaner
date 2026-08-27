from __future__ import annotations

import truststore


def main(argv: list[str] | None = None) -> int:
    """Configure system certificate trust before importing the HTTP client."""
    truststore.inject_into_ssl()

    # Import only after SSL injection so requests/urllib3 see the patched context.
    from .cli import main as cli_main

    return cli_main(argv)
