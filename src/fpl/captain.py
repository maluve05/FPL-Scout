"""Captain picks for the next gameweek.

The captain score weights recent form and expected goal involvements
against the difficulty of the next fixture:

    captain score = (form + 1) x fixture factor + 2 x xGI/90

where the fixture factor is (6 - difficulty) / 3, so an easy fixture
(difficulty 1) multiplies form by 1.67 and a hard one (difficulty 5)
by 0.33. A player with no fixture next gameweek (a blank) scores
zero and is flagged, never picked.
"""

from .scout import player_metrics
from .team import next_fixture_info


def captain_score(metrics, difficulty):
    """Score for one player against one fixture difficulty (1-5)."""
    if difficulty is None:
        return 0.0
    factor = (6.0 - difficulty) / 3.0
    return (metrics["form"] + 1.0) * factor + 2.0 * metrics["xgi90"]


def captain_reason(metrics, fixture):
    player = metrics["player"]
    if fixture is None:
        return "%s — no fixture next gameweek" % player["web_name"]
    return "%s — form %.1f vs %s (%s), difficulty %d, %.2f xGI/90" % (
        player["web_name"],
        metrics["form"],
        fixture["opponent"],
        "home" if fixture["home"] else "away",
        fixture["difficulty"],
        metrics["xgi90"],
    )


def captain_picks(store, squad, from_event, weeks=3, limit=3):
    """Top captain picks from the squad, each with a score and reason."""
    results = []
    for entry in squad:
        player = entry.get("player")
        if player is None:
            continue
        if (player.get("status") or "a") == "i":
            continue
        metrics = player_metrics(store, player, from_event, weeks=weeks)
        fixture = next_fixture_info(store, player, from_event)
        difficulty = fixture["difficulty"] if fixture else None
        metrics["fixture"] = fixture
        metrics["captain_score"] = captain_score(metrics, difficulty)
        metrics["captain_reason"] = captain_reason(metrics, fixture)
        results.append(metrics)
    results.sort(key=lambda m: m["captain_score"], reverse=True)
    return results[:limit]


def pool_captain_picks(store, from_event, weeks=3, limit=3):
    """Top captain picks from the whole player pool (for comparison
    with the squad picks). Same scoring, same blank rule."""
    results = []
    for player in store.players():
        if (player.get("minutes") or 0) < 90:
            continue
        if (player.get("status") or "a") == "i":
            continue
        metrics = player_metrics(store, player, from_event, weeks=weeks)
        fixture = next_fixture_info(store, player, from_event)
        difficulty = fixture["difficulty"] if fixture else None
        metrics["fixture"] = fixture
        metrics["captain_score"] = captain_score(metrics, difficulty)
        metrics["captain_reason"] = captain_reason(metrics, fixture)
        results.append(metrics)
    results.sort(key=lambda m: m["captain_score"], reverse=True)
    return results[:limit]
