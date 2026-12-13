import argparse
import asyncio
import logging
from pathlib import Path
import sqlite3

from bleak.exc import BleakError

from .app import LOGGER, run_monitor
from .config import load_config
from .telegram import TelegramError, send_telegram


class CliArgs(argparse.Namespace):
    config: Path
    state: Path
    once: bool
    dry_run: bool
    test_telegram: bool


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m blackout_checker",
        description="Infer outages from Jiabaida battery current.",
    )
    parser.add_argument("--config", type=Path, default=Path("config.json"))
    parser.add_argument("--state", type=Path, default=Path("monitor.db"))
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--once", action="store_true", help="Print one battery reading and exit.")
    modes.add_argument("--dry-run", action="store_true", help="Log estimates without sending Telegram alerts.")
    modes.add_argument("--test-telegram", action="store_true", help="Send a single Telegram test message and exit.")
    args = parser.parse_args(namespace=CliArgs())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    try:
        config = load_config(args.config)
        config.validate(
            require_battery=not args.test_telegram,
            require_telegram=not (args.once or args.dry_run),
        )
        if args.test_telegram:
            send_telegram(config, "Blackout checker test message.")
            LOGGER.info("Telegram confirmed delivery.")
        else:
            asyncio.run(run_monitor(config, args.state, once=args.once, dry_run=args.dry_run))
    except (OSError, BleakError, TypeError, ValueError, TelegramError, sqlite3.Error) as error:
        LOGGER.error("%s: %s", type(error).__name__, error)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
