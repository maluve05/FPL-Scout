"""Transfer suggestions that respect the FPL rules.

A sell candidate is ranked by how much the squad would gain from
moving it on: injured or doubtful status, cold form, hard fixtures.
A replacement must be the same position, affordable (its cost is no
more than the outgoing player's cost plus the bank), not already in
the squad, and must keep the club count at three or fewer. Every
suggestion is checked with validate_transfer before it is shown — a
transfer that breaks a rule is never suggested.

Prices used are the live prices from the API. FPL selling prices can
differ slightly from live prices when a player has risen since
purchase; the check uses live prices and says so in the output.
"""

from .config import POSITION_IDS
from .scout import fixture_ease, player_metrics, reason, scout_score
from .team import squad_club_counts

POSITION_LIMITS = {1: 2, 2: 5, 3: 5, 4: 3}
MAX_PER_CLUB = 3


def validate_transfer(squad, outgoing, incoming, bank):
    """Check a one-for-one swap against the FPL rules.

    squad is the resolved squad (config entries with live players).
    outgoing and incoming are player dicts from the cache. bank is in
    £m. Returns (ok, reasons) — reasons is empty when ok is True.
    """
    reasons = []
    if outgoing is None or incoming is None:
        return False, ["missing player data"]
    if outgoing["element_type"] != incoming["element_type"]:
        reasons.append("different positions")
    owned_ids = {
        e["player"]["id"] for e in squad if e.get("player") is not None
    }
    if incoming["id"] in owned_ids:
        reasons.append("already in the squad")
    out_cost = outgoing["now_cost"] / 10.0
    in_cost = incoming["now_cost"] / 10.0
    if in_cost > out_cost + bank + 1e-9:
        reasons.append(
            "costs £%.1fm, only £%.1fm available "
            "(outgoing £%.1fm + bank £%.1fm)"
            % (in_cost, out_cost + bank, out_cost, bank)
        )
    clubs = squad_club_counts(squad)
    out_team = outgoing["team"]
    in_team = incoming["team"]
    # The outgoing player leaves, so its club count drops by one.
    # The incoming player's club count rises by one.
    in_club_count = clubs.get(_short_for_team(squad, in_team), 0)
    if in_team != out_team and in_club_count >= MAX_PER_CLUB:
        reasons.append("would be 4 players from one club")
    if (incoming.get("status") or "a") == "i":
        reasons.append("incoming player is injured")
    return (not reasons), reasons


def _short_for_team(squad, team_id):
    for entry in squad:
        player = entry.get("player")
        if player is not None and player["team"] == team_id:
            return entry.get("team_short")
    return None


def sell_score(metrics):
    """Higher means a stronger case to sell. Status dominates, then
    form, then fixtures."""
    score = 0.0
    status = metrics["status"]
    if status == "i":
        score += 10.0
    elif status == "d":
        score += 6.0
    elif status not in ("a",):
        score += 4.0
    score += max(0.0, 5.0 - metrics["form"])
    if metrics["ease"] is not None:
        score += max(0.0, 3.0 - metrics["ease"])
    return score


def sell_reason(metrics):
    player = metrics["player"]
    parts = []
    if metrics["status"] != "a":
        parts.append(metrics["news"] or "not available")
    parts.append("form %.1f" % metrics["form"])
    if metrics["ease"] is not None:
        parts.append("fixtures ease %.1f" % metrics["ease"])
    parts.append("%d pts total" % (player.get("total_points") or 0))
    return "%s — %s" % (player["web_name"], ", ".join(parts))


def sell_candidates(store, squad, from_event, weeks=3, limit=5):
    """Rank the squad by case to sell. Returns metrics dicts with a
    sell score and a reason."""
    results = []
    for entry in squad:
        player = entry.get("player")
        if player is None:
            continue
        metrics = player_metrics(store, player, from_event, weeks=weeks)
        metrics["sell_score"] = sell_score(metrics)
        metrics["sell_reason"] = sell_reason(metrics)
        results.append(metrics)
    results.sort(key=lambda m: m["sell_score"], reverse=True)
    return results[:limit]


def replacements(store, squad, outgoing, bank, from_event,
                 weeks=3, limit=3):
    """Best replacements for an outgoing player, all rule-checked."""
    position = outgoing["element_type"]
    owned_ids = {
        e["player"]["id"] for e in squad if e.get("player") is not None
    }
    out_cost = outgoing["now_cost"] / 10.0
    results = []
    for player in store.players():
        if player["element_type"] != position:
            continue
        if player["id"] in owned_ids:
            continue
        if (player.get("minutes") or 0) < 90:
            continue
        if (player.get("status") or "a") == "i":
            continue
        if player["now_cost"] / 10.0 > out_cost + bank + 1e-9:
            continue
        ok, _ = validate_transfer(squad, outgoing, player, bank)
        if not ok:
            continue
        metrics = player_metrics(store, player, from_event, weeks=weeks)
        metrics["score"] = scout_score(metrics)
        metrics["reason"] = reason(metrics)
        results.append(metrics)
    results.sort(key=lambda m: m["score"], reverse=True)
    return results[:limit]


def transfer_plan(store, squad, bank, from_event, weeks=3,
                  sells=3, replacements_per_sell=3):
    """Top sell candidates, each with rule-checked replacements."""
    plan = []
    for sell in sell_candidates(store, squad, from_event, weeks=weeks, limit=sells):
        outgoing = sell["player"]
        options = replacements(
            store, squad, outgoing, bank, from_event,
            weeks=weeks, limit=replacements_per_sell,
        )
        plan.append({"sell": sell, "options": options})
    return plan


def validate_squad(squad):
    """Check a whole squad against the FPL rules. Returns a list of
    problems (empty when the squad is legal)."""
    problems = []
    players = [e["player"] for e in squad if e.get("player") is not None]
    if len(players) != 15:
        problems.append("squad has %d players, not 15" % len(players))
    counts = {}
    for player in players:
        counts[player["element_type"]] = (
            counts.get(player["element_type"], 0) + 1
        )
    for element_type, wanted in POSITION_LIMITS.items():
        got = counts.get(element_type, 0)
        if got != wanted:
            problems.append(
                "position %d: %d players, need %d"
                % (element_type, got, wanted)
            )
    clubs = {}
    for player in players:
        clubs[player["team"]] = clubs.get(player["team"], 0) + 1
    for team_id, count in clubs.items():
        if count > MAX_PER_CLUB:
            problems.append(
                "team %d has %d players (max %d)"
                % (team_id, count, MAX_PER_CLUB)
            )
    return problems
