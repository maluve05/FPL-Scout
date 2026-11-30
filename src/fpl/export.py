"""Export the dashboard data file (docs/data.json).

Everything on the dashboard comes from this one file: the team view,
the scout list, captain picks, transfer suggestions and fixture runs.
All values come from the local cache (which comes from the official
FPL API) or the team config — nothing is invented here.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from .captain import captain_picks, pool_captain_picks
from .config import load_config, resolve_team_info
from .fixtures import best_runs, format_run, team_runs, worst_runs
from .scout import player_metrics, reason, scout as scout_players, scout_score
from .team import build_team_view, next_fixture_info
from .transfers import transfer_plan


def build_dashboard_data(store, config, api=None):
    """Assemble the full dashboard payload from the cache."""
    info = resolve_team_info(store, config, api)
    squad, source, notes = info["squad"], info["source"], info["notes"]
    current = store.current_event()
    nxt = store.next_event()
    from_event = nxt["id"] if nxt else 1

    team_view = build_team_view(store, squad, info["bank"], from_event)

    scout_rows = []
    for metrics in scout_players(store, from_event, limit=20, weeks=3):
        player = metrics["player"]
        team = store.team_by_id(player["team"])
        scout_rows.append(
            {
                "name": player["web_name"],
                "team": team["short_name"] if team else "-",
                "position": {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}.get(
                    player["element_type"], "-"
                ),
                "price": metrics["cost"],
                "points": player["total_points"],
                "form": metrics["form"],
                "value": round(metrics["value"], 2),
                "ease": metrics["ease"],
                "xgi90": round(metrics["xgi90"], 2),
                "ict_per_game": round(metrics["ict_per_game"], 1),
                "score": round(metrics["score"], 1),
                "status": metrics["status"],
                "congested": metrics["congested"],
                "blank": metrics["fixtures_found"] < metrics["fixtures_wanted"],
                "reason": metrics["reason"],
            }
        )

    # The full player list, with the same form/value/fixture numbers
    # the scout uses. The dashboard ships it so a visitor can load
    # their own team in the browser: their squad is built from these
    # rows, and only the three small entry calls go over the network.
    player_rows = []
    for player in store.players():
        team = store.team_by_id(player["team"])
        metrics = player_metrics(store, player, from_event, weeks=3)
        player_rows.append(
            {
                "id": player["id"],
                "name": player["web_name"],
                "team": team["short_name"] if team else "-",
                "position": {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}.get(
                    player["element_type"], "-"
                ),
                "price": metrics["cost"],
                "points": player["total_points"],
                "form": metrics["form"],
                "value": round(metrics["value"], 2),
                "ease": metrics["ease"],
                "xgi90": round(metrics["xgi90"], 2),
                "ict_per_game": round(metrics["ict_per_game"], 1),
                "score": round(scout_score(metrics), 1),
                "status": metrics["status"],
                "news": metrics["news"],
                "congested": metrics["congested"],
                "blank": metrics["fixtures_found"] < metrics["fixtures_wanted"],
                "minutes": player.get("minutes") or 0,
                "reason": reason(metrics),
                "next_fixture": next_fixture_info(store, player, from_event),
            }
        )

    def _captain_row(pick):
        return {
            "name": pick["player"]["web_name"],
            "score": round(pick["captain_score"], 1),
            "reason": pick["captain_reason"],
        }

    runs = team_runs(store, from_event, weeks=5)

    def _run_row(run):
        return {
            "team": run["team"]["short_name"],
            "avg_difficulty": run["avg_difficulty"],
            "fixtures": format_run(run),
            "blanks": run["blanks"],
            "doubles": run["doubles"],
        }

    transfer_rows = []
    for item in transfer_plan(store, squad, info["bank"], from_event):
        sell = item["sell"]["player"]
        sell_team = store.team_by_id(sell["team"])
        options = []
        for option in item["options"]:
            candidate = option["player"]
            candidate_team = store.team_by_id(candidate["team"])
            options.append(
                {
                    "name": candidate["web_name"],
                    "team": candidate_team["short_name"] if candidate_team else "-",
                    "price": candidate["now_cost"] / 10.0,
                    "reason": option["reason"],
                }
            )
        transfer_rows.append(
            {
                "sell_name": sell["web_name"],
                "sell_team": sell_team["short_name"] if sell_team else "-",
                "sell_price": sell["now_cost"] / 10.0,
                "sell_reason": item["sell"]["sell_reason"],
                "options": options,
            }
        )

    return {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "current_gameweek": current["id"] if current else None,
            "next_gameweek": nxt["id"] if nxt else None,
            "next_deadline": nxt["deadline_time"] if nxt else None,
            "team_source": source,
            "notes": notes,
        },
        "team": {
            "rows": team_view["rows"],
            "squad_value": team_view["squad_value"],
            "bank": team_view["bank"],
            "total_value": team_view["total_value"],
            "free_transfers": info["free_transfers"],
            "chips": info["chips"],
        },
        "scout": scout_rows,
        "players": player_rows,
        "captain": {
            "squad": [_captain_row(p) for p in captain_picks(store, squad, from_event)],
            "pool": [_captain_row(p) for p in pool_captain_picks(store, from_event)],
        },
        "transfers": transfer_rows,
        "fixtures": {
            "best": [_run_row(r) for r in best_runs(runs)],
            "worst": [_run_row(r) for r in worst_runs(runs)],
            "blanks": [
                {"team": r["team"]["short_name"], "gameweeks": r["blanks"]}
                for r in runs if r["blanks"]
            ],
            "doubles": [
                {"team": r["team"]["short_name"], "gameweeks": r["doubles"]}
                for r in runs if r["doubles"]
            ],
        },
    }


def export(store, config, api, path):
    """Build the dashboard data and write it to path. Returns the data.

    Refuses to write a broken export: an empty scout list, no team
    rows or no next gameweek means the cache or the API response was
    bad, and the previous data.json stays in place.
    """
    data = build_dashboard_data(store, config, api)
    if not data.get("scout"):
        raise ValueError("Refusing to export: scout list is empty.")
    if not data.get("team", {}).get("rows"):
        raise ValueError("Refusing to export: team has no rows.")
    if data.get("meta", {}).get("next_gameweek") is None:
        raise ValueError("Refusing to export: no next gameweek.")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    return data
