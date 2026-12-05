"""Command line entry point for the development foundation."""
import argparse
import json
from pathlib import Path
import sqlite3

from . import __version__
from .events import emit_event
from .providers import LocalDiscoveryProvider
from .status import dashboard_status
from .settings import DEFAULTS, read_settings, write_setting
from .storage import database, default_data_dir, register_candidate

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="cliplard")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--data-dir", type=Path, default=default_data_dir())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="Show local metadata counts")
    discover = commands.add_parser("discover", help="Register local video candidates")
    discover.add_argument("folder", type=Path)
    commands.add_parser("settings-show", help="Show resource preferences")
    setting = commands.add_parser("settings-set", help="Save a resource preference as JSON")
    setting.add_argument("key", choices=sorted(DEFAULTS))
    setting.add_argument("value")
    args = parser.parse_args(argv)
    try:
        with database(args.data_dir.expanduser()) as conn:
            if args.command == "discover":
                scanned = 0
                for candidate in LocalDiscoveryProvider(args.folder).discover():
                    assert candidate.local_path is not None
                    register_candidate(conn, candidate.local_path)
                    scanned += 1
                result = {"scanned": scanned, "publishing_enabled": False}
            elif args.command == "settings-show":
                result = read_settings(conn)
            elif args.command == "settings-set":
                write_setting(conn, args.key, json.loads(args.value))
                result = read_settings(conn)
            else:
                result = dashboard_status(conn)
        if args.command == "discover":
            emit_event("discovery.completed", scanned=scanned)
        elif args.command == "status":
            emit_event("status.completed", source_videos=result["source_videos"])
        else:
            emit_event("settings.completed")
        print(json.dumps(result))
        return 0
    except (OSError, sqlite3.Error, ValueError):
        emit_event("command.failed")
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
