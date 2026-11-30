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
from .captain import captain_picks, pool_captain_picks
from .config import load_config, resolve_team_info
from .export import export as export_dashboard
from .fixtures import best_runs, format_run, team_runs, worst_runs
from .scout import scout as scout_players
from .store import Store
from .team import build_team_view
from .transfers import transfer_plan, validate_squad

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
    """Fetch the bootstrap and fixtures into the local cache.

    The cache is only replaced when the fetched data looks complete.
    A truncated or empty response fails loudly instead of wiping the
    last good data — the dashboard keeps serving the previous export
    until a good refresh lands.
    """
    print("Fetching bootstrap-static ...")
    bootstrap = api_mod.bootstrap_static()
    print("Fetching fixtures ...")
    fixtures = api_mod.fixtures()
    if (
        len(bootstrap.get("elements", [])) < 100
        or not bootstrap.get("teams")
        or not bootstrap.get("events")
        or not fixtures
    ):
        raise SystemExit(
            "Bootstrap or fixtures look incomplete "
            "(%d players, %d teams, %d gameweeks, %d fixtures) — "
            "keeping the last good cache."
            % (
                len(bootstrap.get("elements", [])),
                len(bootstrap.get("teams", [])),
                len(bootstrap.get("events", [])),
                len(fixtures),
            )
        )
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
    info = resolve_team_info(store, config, api_mod)
    squad, source, notes = info["squad"], info["source"], info["notes"]
    nxt = store.next_event()
    from_event = nxt["id"] if nxt else 1
    view = build_team_view(store, squad, info["bank"], from_event)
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
            info["free_transfers"],
            ", ".join(
                "%s: %s" % (name.replace("_", " "), state)
                for name, state in info["chips"].items()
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


def cmd_transfers(args):
    """Transfer suggestions: who to consider selling, and rule-checked
    replacements."""
    store = _store()
    config = load_config(CONFIG_PATH)
    info = resolve_team_info(store, config, api_mod)
    squad, source, notes = info["squad"], info["source"], info["notes"]
    nxt = store.next_event()
    from_event = nxt["id"] if nxt else 1
    bank = info["bank"]
    free = info["free_transfers"]
    problems = validate_squad(squad)
    if nxt:
        print("Transfers — ahead of %s (deadline %s)" % (nxt["name"], nxt["deadline_time"]))
    print("Free transfers: %d  |  Bank: £%.1fm" % (free, bank))
    if free == 0:
        print("Any transfer costs 4 points (no free transfer left).")
    for note in notes:
        print("Note: %s" % note)
    for problem in problems:
        print("Squad problem: %s" % problem)
    print()
    plan = transfer_plan(store, squad, bank, from_event, weeks=3)
    for item in plan:
        sell = item["sell"]
        player = sell["player"]
        team = store.team_by_id(player["team"])
        print(
            "SELL? %s (%s, £%.1fm) — %s"
            % (
                player["web_name"],
                team["short_name"] if team else "-",
                player["now_cost"] / 10.0,
                sell["sell_reason"],
            )
        )
        if not item["options"]:
            print("  No affordable, rule-legal replacement found.")
        for option in item["options"]:
            candidate = option["player"]
            team = store.team_by_id(candidate["team"])
            print(
                "  -> %s (%s, £%.1fm) — %s"
                % (
                    candidate["web_name"],
                    team["short_name"] if team else "-",
                    candidate["now_cost"] / 10.0,
                    option["reason"],
                )
            )
        print()
    print(
        "Prices are live prices from the API; FPL selling prices can "
        "differ slightly when a player has risen since purchase."
    )
    store.close()
    return 0


def cmd_captain(args):
    """Captain picks for the next gameweek, from the squad and the pool."""
    store = _store()
    config = load_config(CONFIG_PATH)
    info = resolve_team_info(store, config, api_mod)
    squad = info["squad"]
    nxt = store.next_event()
    from_event = nxt["id"] if nxt else 1
    if nxt:
        print("Captain — %s (deadline %s)" % (nxt["name"], nxt["deadline_time"]))
    print()
    print("From your squad:")
    for pick in captain_picks(store, squad, from_event):
        print("  %.1f  %s" % (pick["captain_score"], pick["captain_reason"]))
    print()
    print("From the wider pool:")
    for pick in pool_captain_picks(store, from_event):
        print("  %.1f  %s" % (pick["captain_score"], pick["captain_reason"]))
    store.close()
    return 0


def cmd_fixtures(args):
    """Fixture difficulty for the next few gameweeks, best and worst runs."""
    store = _store()
    nxt = store.next_event()
    from_event = nxt["id"] if nxt else 1
    runs = team_runs(store, from_event, weeks=args.weeks)
    if nxt:
        print(
            "Fixtures — %s to Gameweek %d"
            % (nxt["name"], from_event + args.weeks - 1)
        )
    print()
    print("Easiest runs:")
    for run in best_runs(runs):
        print(
            "  %-4s avg %.2f  %s"
            % (
                run["team"]["short_name"],
                run["avg_difficulty"],
                format_run(run),
            )
        )
    print()
    print("Hardest runs:")
    for run in worst_runs(runs):
        print(
            "  %-4s avg %.2f  %s"
            % (
                run["team"]["short_name"],
                run["avg_difficulty"],
                format_run(run),
            )
        )
    print()
    blanks = [r for r in runs if r["blanks"]]
    doubles = [r for r in runs if r["doubles"]]
    if blanks:
        print(
            "Blanks: %s"
            % ", ".join(
                "%s (GW%d)" % (r["team"]["short_name"], gw)
                for r in blanks for gw in r["blanks"]
            )
        )
    else:
        print("Blanks: none in this window.")
    if doubles:
        print(
            "Doubles: %s"
            % ", ".join(
                "%s (GW%d)" % (r["team"]["short_name"], gw)
                for r in doubles for gw in r["doubles"]
            )
        )
    else:
        print("Doubles: none in this window.")
    print()
    print("Fixture data covers Premier League games only.")
    store.close()
    return 0


def cmd_export(args):
    """Build the dashboard data file (docs/data.json)."""
    store = _store()
    config = load_config(CONFIG_PATH)
    data = export_dashboard(store, config, api_mod, ROOT / "docs" / "data.json")
    print("Wrote docs/data.json")
    print(
        "Gameweek %s next, deadline %s; %d scout picks, %d team players."
        % (
            data["meta"]["next_gameweek"],
            data["meta"]["next_deadline"],
            len(data["scout"]),
            len(data["team"]["rows"]),
        )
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

    p_transfers = sub.add_parser("transfers", help="Transfer suggestions for your squad.")
    p_transfers.set_defaults(func=cmd_transfers)

    p_captain = sub.add_parser("captain", help="Captain picks for the next gameweek.")
    p_captain.set_defaults(func=cmd_captain)

    p_fixtures = sub.add_parser("fixtures", help="Fixture difficulty for the next gameweeks.")
    p_fixtures.add_argument("--weeks", type=int, default=5, help="Fixture window in gameweeks.")
    p_fixtures.set_defaults(func=cmd_fixtures)

    p_export = sub.add_parser("export", help="Write the dashboard data file (docs/data.json).")
    p_export.set_defaults(func=cmd_export)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
