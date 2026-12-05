"""Command line entry point for the development foundation."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from . import __version__
from .discovery import discover_local
from .storage import database, default_data_dir, register_candidate

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="cliplard")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--data-dir", type=Path, default=default_data_dir())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="Show local metadata counts")
    discover = commands.add_parser("discover", help="Register local video candidates")
    discover.add_argument("folder", type=Path)
    args = parser.parse_args(argv)
    try:
        with database(args.data_dir.expanduser()) as conn:
            if args.command == "discover":
                scanned = 0
                for path in discover_local(args.folder):
                    register_candidate(conn, path)
                    scanned += 1
                result = {"scanned": scanned, "publishing_enabled": False}
            else:
                total = conn.execute("SELECT COUNT(*) FROM source_videos").fetchone()[0]
                result = {"version": __version__, "source_videos": total,
                          "publishing_enabled": False}
        print(json.dumps(result))
        return 0
    except (OSError, sqlite3.Error) as exc:
        print(f"ClipLard: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
