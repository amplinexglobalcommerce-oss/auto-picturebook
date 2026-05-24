from __future__ import annotations

import argparse
import sys

from .runtime import create_app


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="childrenbooks-ai",
        description="ChildrenBooks local web console",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve_parser = subparsers.add_parser("serve", help="start the local web console")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", default=8765, type=int)

    subparsers.add_parser("seed-demo", help="seed a demo project and tasks")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    app = create_app()

    if args.command == "seed-demo":
        app.seed_demo_data()
        print("Demo data seeded.")
        return 0

    if args.command == "serve":
        app.run(args.host, args.port)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
