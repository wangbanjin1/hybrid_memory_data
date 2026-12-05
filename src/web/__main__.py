"""CLI launcher for EvalBench Studio (`python -m src.web`)."""

from __future__ import annotations

import argparse

import uvicorn

from src.web.app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Start EvalBench Studio server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (use 0.0.0.0 for LAN sharing)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port")
    args = parser.parse_args()
    app = create_app()
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
