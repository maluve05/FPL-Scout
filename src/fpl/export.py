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
from .config import load_config, resolve_squad
from .fixtures import best_runs, format_run, team_runs, worst_runs
from .scout import scout as scout_players
from .team import build_team_view
from .transfers import transfer_plan


def build_dashboard_data(store, config, api=None):
    """Assemble the full dashboard payload from the cache."""
    squad, source, notes = resolve_squad(store, config, api)
    current = store.current_event()
    nxt = store.next_event()
    from_event = nxt["id"] if nxt else 1

    team_view = build_team_view(store, squad, config.get("bank", 0.0), from_event)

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
    for item in transfer_plan(store, squad, config.get("bank", 0.0), from_event):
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
            "free_transfers": config.get("free_transfers", 0),
            "chips": config.get("chips", {}),
        },
        "scout": scout_rows,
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
    """Build the dashboard data and write it to path. Returns the data."""
    data = build_dashboard_data(store, config, api)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    return data
