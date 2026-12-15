"""Command-line entry point. JSON result on stdout, progress on stderr."""

import argparse
import logging
import math
import sys
from pathlib import Path

from dealerflow.config import LIVE_CONFIG_NAME, ConfigError, build_settings
from dealerflow.models import Mode
from dealerflow.reporting import to_json
from dealerflow.workflow import run


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse exits 2 by default, which here means blocked or unconfirmed.
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def _seconds(value: str) -> float:
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("must be a positive number")
    return seconds


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="dealerflow", description="Test a dealership's new-vehicle inquiry flow.")
    parser.add_argument("url", help="dealership homepage (http or https)")
    parser.add_argument("--dry-run", action="store_true", help="never submit, even if authorized")
    # Some sites refuse a headless browser; see docs/troubleshooting.md.
    parser.add_argument("--headed", action=argparse.BooleanOptionalAction, default=True,
                        help="show the browser window (default: on)")
    parser.add_argument("--timeout", type=_seconds, default=30.0, metavar="SECONDS",
                        help="limit per browser operation (default: 30)")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"), metavar="DIR")
    parser.add_argument("--trace", action="store_true", help="save a Playwright trace")
    parser.add_argument("--live-config", type=Path, default=None, metavar="FILE",
                        help=f"live authorization file (default: ./{LIVE_CONFIG_NAME} if present)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    try:
        if args.live_config and not args.live_config.is_file():
            raise ConfigError(f"{args.live_config} does not exist")
        settings = build_settings(
            args.url,
            dry_run=args.dry_run,
            headed=args.headed,
            timeout_seconds=args.timeout,
            output_dir=args.output_dir,
            trace=args.trace,
            live_config_path=args.live_config or Path(LIVE_CONFIG_NAME),
        )
        if settings.mode is Mode.DRY_RUN and not settings.dry_run:
            print(
                f"WARNING: no {LIVE_CONFIG_NAME} approves this site, so nothing will be submitted.\n"
                f"To submit: cp dealerflow.live.example.json {LIVE_CONFIG_NAME}",
                file=sys.stderr,
            )
        result = run(settings)
    except (ConfigError, OSError) as exc:
        print(f"dealerflow: error: {exc}", file=sys.stderr)
        return 1
    print(to_json(result))
    return result.status.exit_code
