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
from .config import load_config, resolve_squad
from .scout import scout as scout_players
from .store import Store
from .team import build_team_view

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "fpl.db"
CONFIG_PATH = ROOT / "config" / "team.yaml"


def _store():
    return Store(DB_PATH)


def _print_table(headers, rows):
    """Plain fixed-width table (no dependencies)."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    fmt = "  ".join("{:<%d}" % w for w in widths)
    print(fmt.format(*headers))
    print(fmt.format(*["-" * w for w in widths]))
    for row in rows:
        print(fmt.format(*[str(c) for c in row]))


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


def cmd_team(args):
    """Show the squad with live prices, form, status and next fixtures."""
    store = _store()
    config = load_config(CONFIG_PATH)
    squad, source, notes = resolve_squad(store, config, api_mod)
    nxt = store.next_event()
    from_event = nxt["id"] if nxt else 1
    view = build_team_view(store, squad, config.get("bank", 0.0), from_event)
    if nxt:
        print(
            "Your team — %s (deadline %s)"
            % (nxt["name"], nxt["deadline_time"])
        )
    print("Source: %s squad" % source)
    for note in notes:
        print("Note: %s" % note)
    print()
    headers = ["Player", "Team", "Pos", "Price", "Pts", "Form", "Next", "Status"]
    rows = []
    for row in view["rows"]:
        fixture = row["next_fixture"]
        if fixture:
            next_text = "%s (%s) d%d" % (
                fixture["opponent"],
                "H" if fixture["home"] else "A",
                fixture["difficulty"],
            )
        else:
            next_text = "-"
        rows.append(
            [
                row["web_name"],
                row["team_short"] or "-",
                row["position"] or "-",
                ("£%.1fm" % row["cost"]) if row["cost"] is not None else "-",
                row["total_points"] if row["total_points"] is not None else "-",
                ("%.1f" % row["form"]) if row["form"] is not None else "-",
                next_text,
                row["status"],
            ]
        )
    _print_table(headers, rows)
    print()
    print(
        "Squad value £%.1fm  |  Bank £%.1fm  |  Total £%.1fm  |  %d players"
        % (
            view["squad_value"],
            view["bank"],
            view["total_value"],
            view["count"],
        )
    )
    print(
        "Free transfers: %d  |  Chips: %s"
        % (
            config.get("free_transfers", 0),
            ", ".join(
                "%s: %s" % (name.replace("_", " "), state)
                for name, state in config.get("chips", {}).items()
            ),
        )
    )
    if view["missing"]:
        print("Warning: %d player(s) have no live data." % view["missing"])
    store.close()
    return 0


def cmd_scout(args):
    """Rank the best players to watch by form, value, fixtures and output."""
    store = _store()
    nxt = store.next_event()
    from_event = nxt["id"] if nxt else 1
    results = scout_players(
        store,
        from_event,
        position=args.position,
        max_price=args.max_price,
        limit=args.limit,
        weeks=args.weeks,
    )
    if nxt:
        print(
            "Scout — best players for %s onwards (next %d gameweeks)"
            % (nxt["name"], args.weeks)
        )
    print(
        "Score = 2x form + 10x value + 2x fixture ease + 8x xGI/90 "
        "+ 0.15x ICT/game. Injured players excluded; doubtful flagged."
    )
    print()
    headers = ["#", "Player", "Team", "Pos", "Price", "Form", "Val", "Ease", "xGI/90", "ICT/g", "Flags"]
    rows = []
    for i, metrics in enumerate(results, start=1):
        player = metrics["player"]
        team = store.team_by_id(player["team"])
        flags = []
        if metrics["status"] != "a":
            flags.append(metrics["status"])
        if metrics["congested"]:
            flags.append("congested")
        if metrics["fixtures_found"] < metrics["fixtures_wanted"]:
            flags.append("blank")
        rows.append(
            [
                i,
                player["web_name"],
                team["short_name"] if team else "-",
                {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}.get(
                    player["element_type"], "-"
                ),
                "£%.1fm" % metrics["cost"],
                "%.1f" % metrics["form"],
                "%.2f" % metrics["value"],
                ("%.1f" % metrics["ease"]) if metrics["ease"] is not None else "-",
                "%.2f" % metrics["xgi90"],
                "%.1f" % metrics["ict_per_game"],
                ",".join(flags) if flags else "-",
            ]
        )
    _print_table(headers, rows)
    print()
    for metrics in results[:5]:
        print("  " + metrics["reason"])
    print()
    print(
        "Note: rotation flags cover league fixture congestion only — "
        "European and cup fixtures are not published by the FPL API."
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

    p_team = sub.add_parser("team", help="Show your squad with live prices and fixtures.")
    p_team.set_defaults(func=cmd_team)

    p_scout = sub.add_parser("scout", help="Rank the best players to watch.")
    p_scout.add_argument("--position", choices=["GK", "DEF", "MID", "FWD"], default=None)
    p_scout.add_argument("--max-price", type=float, default=None, help="Max price in £m.")
    p_scout.add_argument("--limit", type=int, default=20)
    p_scout.add_argument("--weeks", type=int, default=3, help="Fixture window in gameweeks.")
    p_scout.set_defaults(func=cmd_scout)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
