"""CLI launcher for EvalBench Studio (`python -m src.web`)."""

from __future__ import annotations

import argparse
import os

import uvicorn

from src.web.app import create_app


def main() -> None:
    default_host = os.environ.get("EVALBENCH_HOST", "127.0.0.1")
    default_port = int(os.environ.get("EVALBENCH_PORT", "8001"))
    parser = argparse.ArgumentParser(description="Start EvalBench Studio server")
    parser.add_argument("--host", default=default_host, help="Bind host (use 0.0.0.0 for LAN sharing)")
    parser.add_argument("--port", type=int, default=default_port, help="Bind port (default: 8001)")
    args = parser.parse_args()
    app = create_app()
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
