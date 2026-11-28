"""Your squad, with live prices, form, status and next fixtures."""

from .config import POSITION_IDS


def next_fixture_info(store, player, from_event):
    """The next fixture for a player's club from a gameweek onwards.

    Returns a dict with opponent, home/away, difficulty (1-5, lower is
    easier), kickoff and gameweek — or None if the club has no fixture
    in the cached list.
    """
    if player is None:
        return None
    fixtures = store.upcoming_fixtures(player["team"], from_event, limit=1)
    if not fixtures:
        return None
    fixture = fixtures[0]
    home = fixture["team_h"] == player["team"]
    opponent_id = fixture["team_a"] if home else fixture["team_h"]
    opponent = store.team_by_id(opponent_id)
    return {
        "opponent": opponent["short_name"] if opponent else "?",
        "home": home,
        "difficulty": (
            fixture["team_h_difficulty"] if home
            else fixture["team_a_difficulty"]
        ),
        "kickoff": fixture["kickoff_time"],
        "event": fixture["event"],
    }


def status_text(player):
    """Short status line from the FPL API's own fields."""
    if player is None:
        return "no live data"
    status = player.get("status") or "a"
    if status == "a":
        return "available"
    news = (player.get("news") or "").strip()
    if news:
        return news
    labels = {
        "i": "injured",
        "d": "doubtful",
        "u": "unavailable",
        "s": "suspended",
        "n": "not available",
    }
    return labels.get(status, status)


def build_team_view(store, squad, bank, from_event):
    """One row per squad player, grouped by position, plus totals.

    Rows carry the live price from the API (the snapshot price is kept
    alongside for comparison) and the next fixture. Totals use live
    prices only; players with no live data are excluded from the value
    and counted separately.
    """
    rows = []
    value = 0.0
    missing = 0
    for entry in squad:
        player = entry.get("player")
        if player is None:
            missing += 1
            rows.append(
                {
                    "web_name": entry.get("web_name"),
                    "team_short": entry.get("team_short"),
                    "position": entry.get("position"),
                    "cost": None,
                    "cost_snapshot": entry.get("cost_snapshot"),
                    "total_points": None,
                    "form": None,
                    "status": "no live data",
                    "next_fixture": None,
                }
            )
            continue
        value += player["now_cost"] / 10.0
        rows.append(
            {
                "web_name": player["web_name"],
                "team_short": entry.get("team_short"),
                "position": entry.get("position"),
                "cost": player["now_cost"] / 10.0,
                "cost_snapshot": entry.get("cost_snapshot"),
                "total_points": player["total_points"],
                "form": player["form"],
                "status": status_text(player),
                "next_fixture": next_fixture_info(store, player, from_event),
            }
        )
    order = {"GK": 0, "DEF": 1, "MID": 2, "FWD": 3}
    rows.sort(key=lambda r: (order.get(r["position"], 9), r["web_name"]))
    return {
        "rows": rows,
        "squad_value": round(value, 1),
        "bank": bank,
        "total_value": round(value + bank, 1),
        "count": len(rows),
        "missing": missing,
    }


def squad_position_counts(squad):
    """How many players per position are in the squad."""
    counts = {"GK": 0, "DEF": 0, "MID": 0, "FWD": 0}
    for entry in squad:
        position = entry.get("position")
        if position in counts:
            counts[position] += 1
    return counts


def squad_club_counts(squad):
    """How many players per club are in the squad."""
    counts = {}
    for entry in squad:
        club = entry.get("team_short")
        if club:
            counts[club] = counts.get(club, 0) + 1
    return counts
