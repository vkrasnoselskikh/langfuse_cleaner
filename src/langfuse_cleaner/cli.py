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
        description="Удаляет трейсы Langfuse старше заданного количества дней.",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="выполнить удаление; без флага работает dry-run",
    )
    parser.add_argument("--days", type=int, help="переопределить срок хранения в днях")
    parser.add_argument(
        "--max-traces",
        type=int,
        help="не начинать удаление, если найдено больше указанного числа traces",
    )
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="отключить progress bar, например при записи вывода в cron-лог",
    )
    parser.add_argument("--verbose", action="store_true", help="подробные логи")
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
            raise ConfigurationError("--days должен быть больше нуля")
        if args.max_traces is not None and args.max_traces <= 0:
            raise ConfigurationError("--max-traces должен быть больше нуля")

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
            "DRY-RUN: найдено %d traces старше %s. Для удаления добавьте --execute.",
            report.candidates,
            cutoff,
        )
        if report.skipped_not_expired:
            logger.warning(
                "Пропущено %d traces, timestamp которых не старше границы.",
                report.skipped_not_expired,
            )
        return 0

    logger.info(
        "Готово: кандидатов=%d, удалено=%d, уже отсутствовало=%d, ошибок=%d.",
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
