"""CLI entrypoint for launching the PrivataPH desktop application."""

from __future__ import annotations

import argparse
import json

from privataph.ui import launch_app


def main(argv: list[str] | None = None) -> int:
    """Launch the offline PrivataPH desktop application."""
    parser = argparse.ArgumentParser(
        prog="python -m privataph",
        description="PrivataPH — Academic local-first Philippine identifier redaction desktop app.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run automated live Evergreen WebView2 smoke verification and exit.",
    )
    args = parser.parse_args(argv)
    exit_code, report = launch_app(self_test=args.self_test)
    if args.self_test or exit_code != 0:
        print(json.dumps(report, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
