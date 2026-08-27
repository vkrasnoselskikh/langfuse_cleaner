from __future__ import annotations

import argparse
import logging
import sys

from .cleaner import TraceCleaner
from .client import LangfuseApiError, LangfuseClient
from .config import ConfigurationError, Settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="langfuse-cleaner",
        description="Delete Langfuse traces older than the configured number of days.",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="perform deletion; without this flag the command runs in dry-run mode",
    )
    parser.add_argument("--days", type=int, help="override the retention period in days")
    parser.add_argument(
        "--max-traces",
        type=int,
        help="abort before deletion if more than this many traces are found",
    )
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="disable progress bars, for example when writing output to a cron log",
    )
    parser.add_argument("--verbose", action="store_true", help="enable verbose logging")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logger = logging.getLogger("langfuse_cleaner")

    try:
        settings = Settings.from_env()
        retention_days = args.days if args.days is not None else settings.retention_days
        if retention_days <= 0:
            raise ConfigurationError("--days must be greater than zero")
        if args.max_traces is not None and args.max_traces <= 0:
            raise ConfigurationError("--max-traces must be greater than zero")

        client = LangfuseClient(
            host=settings.host,
            public_key=settings.public_key,
            secret_key=settings.secret_key,
            page_size=settings.page_size,
            timeout_seconds=settings.timeout_seconds,
        )
        report = TraceCleaner(client, retention_days).run(
            execute=args.execute,
            max_traces=args.max_traces,
            show_progress=not args.no_progress,
        )
    except (ConfigurationError, LangfuseApiError, RuntimeError) as exc:
        logger.error("%s", exc)
        return 2

    cutoff = report.cutoff.isoformat().replace("+00:00", "Z")
    if not args.execute:
        logger.info(
            "DRY-RUN: found %d traces older than %s. Add --execute to delete them.",
            report.candidates,
            cutoff,
        )
        if report.skipped_not_expired:
            logger.warning(
                "Skipped %d traces whose timestamp is not older than the cutoff.",
                report.skipped_not_expired,
            )
        return 0

    logger.info(
        "Completed: candidates=%d, deleted=%d, already missing=%d, failures=%d.",
        report.candidates,
        report.deleted,
        report.already_missing,
        len(report.failures),
    )
    for trace_id, error in report.failures:
        logger.error("Trace %s: %s", trace_id, error)
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
