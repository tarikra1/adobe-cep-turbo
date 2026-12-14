#!/usr/bin/env python3
"""Command-line interface for Adobe CEP Turbo Bridge & Pre-Compute CLI (`adobe-turbo`)."""

from __future__ import annotations

import argparse
import json
import sys
from . import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="adobe-turbo",
        description='Sub-200ms atomic CEP ExtendScript dispatcher, Dynamic-Link headless crash guard, non-blocking FFmpeg UI-event detector, and batch media pre-compute CLI for After Effects & Premiere Pro.',
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--info-json",
        action="store_true",
        help="Print package capabilities and module diagnostics as JSON and exit.",
    )
    parser.add_argument(
        "passthrough",
        nargs="*",
        help="Arguments forwarded to the primary `turbo` engine when invoked directly.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "--version", "--info-json"):
        parser = build_parser()
        args = parser.parse_args(argv if argv else ["--help"])
        if getattr(args, "info_json", False):
            print(
                json.dumps(
                    {
                        "package": "adobe-cep-turbo",
                        "module": "adobe_cep_turbo",
                        "version": __version__,
                        "primary_engine": "turbo",
                        "status": "ready",
                    },
                    indent=2,
                )
            )
            return 0
        return 0

    from . import turbo as engine

    if hasattr(engine, "main"):
        old_argv = sys.argv
        try:
            sys.argv = ["adobe-turbo", *argv]
            res = engine.main()
            return int(res) if isinstance(res, int) else 0
        finally:
            sys.argv = old_argv
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
