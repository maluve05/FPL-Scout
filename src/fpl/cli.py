"""Command-line interface for FPL Scout.

Usage (from the repository root):
    python run.py refresh
    python run.py team
    python run.py scout [--position POS] [--max-price N] [--limit N] [--weeks N]
    python run.py transfers
    python run.py captain
    python run.py fixtures [--weeks N]
    python run.py export
"""

import argparse
import sys
from pathlib import Path

from . import api as api_mod
from .store import Store

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "fpl.db"


def _store():
    return Store(DB_PATH)


def cmd_refresh(args):
    """Fetch the bootstrap and fixtures into the local cache."""
    print("Fetching bootstrap-static ...")
    bootstrap = api_mod.bootstrap_static()
    print("Fetching fixtures ...")
    fixtures = api_mod.fixtures()
    store = _store()
    n_teams, n_events, n_players = store.upsert_bootstrap(bootstrap)
    n_fixtures = store.upsert_fixtures(fixtures)
    current = store.current_event()
    nxt = store.next_event()
    print(
        "Cached %d players, %d teams, %d gameweeks, %d fixtures."
        % (n_players, n_teams, n_events, n_fixtures)
    )
    if current:
        print("Current: %s" % current["name"])
    if nxt:
        print(
            "Next: %s — deadline %s"
            % (nxt["name"], nxt["deadline_time"])
        )
    store.close()
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="fpl", description="FPL Scout — form, fixtures, value, transfers, captain."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_refresh = sub.add_parser("refresh", help="Fetch latest FPL data into the cache.")
    p_refresh.set_defaults(func=cmd_refresh)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
