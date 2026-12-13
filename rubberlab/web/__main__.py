"""Entrypoint for `python -m rubberlab.web --db <file> [--host 127.0.0.1] [--port 8765] [--init]`."""

import argparse
import sys
from pathlib import Path

from rubberlab.store import sqlite_store
from rubberlab.web.server import create_server


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="rubberlab.web",
        description="Run the local standalone RUBBERLAB formulation & scientific workbench.",
    )
    parser.add_argument("--db", required=True, help="Path to SQLite database file")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default 8765)")
    parser.add_argument(
        "--init",
        action="store_true",
        help="Initialize or migrate the database and seed offline scientific references on startup",
    )
    args = parser.parse_args()

    db_path = Path(args.db)
    if args.init:
        sqlite_store.init_db(db_path)
        sqlite_store.seed_scientific_references(db_path)

    server = create_server(db_path=db_path, host=args.host, port=args.port)
    actual_port = server.server_address[1]
    sys.stdout.write(f"RUBBERLAB workbench listening on http://{args.host}:{actual_port} (db={db_path})\n")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
