"""Scout: rank players by form, value, fixtures, expected output and ICT.

The score is transparent and documented in the README:

    score = 2 x form + 10 x value + 2 x fixture ease
            + 8 x expected goal involvements per 90
            + 0.15 x ICT per game (capped at 20)

- form: the FPL form figure (rolling points per game)
- value: points per game per £m
- fixture ease: 6 minus the average difficulty of the next few
  gameweeks (difficulty 1-5, lower is easier)
- expected goal involvements per 90: expected goals + expected
  assists, per 90 minutes played
- ICT per game: the FPL ICT index divided by games played

Rotation risk is flagged from league fixture congestion (three games
in a week — a double gameweek plus a midweek round). The FPL API does
not publish European or cup fixtures, so midweek cup games are not
visible here — that limit is stated in the output, not hidden.
"""

from datetime import datetime, timedelta, timezone

from .config import POSITION_IDS

MIN_MINUTES = 90
# A pile-up is three league games inside a week (a double gameweek
# plus a midweek round). Two games a week is the normal December
# schedule for every club, so it is not flagged.
CONGESTION_WINDOW_DAYS = 7
CONGESTION_MIN_FIXTURES = 3


def fixture_difficulties(store, team_id, from_event, weeks):
    """Difficulties (1-5) of a team's next fixtures, easiest first."""
    fixtures = store.upcoming_fixtures(team_id, from_event, limit=weeks)
    difficulties = []
    for fixture in fixtures:
        home = fixture["team_h"] == team_id
        difficulties.append(
            fixture["team_h_difficulty"] if home
            else fixture["team_a_difficulty"]
        )
    return difficulties


def fixture_ease(store, team_id, from_event, weeks):
    """6 minus the average difficulty of the next fixtures.

    Returns None when the team has no fixtures in the window.
    """
    difficulties = fixture_difficulties(store, team_id, from_event, weeks)
    if not difficulties:
        return None
    return 6.0 - sum(difficulties) / len(difficulties)


def is_congested(store, team_id, from_event, days=14):
    """True when a club has three league fixtures inside a week in
    the next fortnight — a pile-up that raises rotation risk. Two
    games a week is the normal December schedule for every club, so
    it is not flagged."""
    fixtures = store.upcoming_fixtures(team_id, from_event, limit=10)
    kickoffs = []
    for fixture in fixtures:
        kickoff = fixture.get("kickoff_time")
        if not kickoff:
            continue
        kickoffs.append(
            datetime.fromisoformat(kickoff.replace("Z", "+00:00"))
        )
    if len(kickoffs) < CONGESTION_MIN_FIXTURES:
        return False
    now = datetime.now(timezone.utc)
    kickoffs = sorted(k for k in kickoffs if k >= now)
    window = timedelta(days=CONGESTION_WINDOW_DAYS)
    horizon = timedelta(days=days)
    for i, start in enumerate(kickoffs):
        if start - now > horizon:
            break
        count = sum(1 for k in kickoffs[i:] if k - start <= window)
        if count >= CONGESTION_MIN_FIXTURES:
            return True
    return False


def player_metrics(store, player, from_event, weeks=3):
    """All scout inputs for one player, from cached data only."""
    minutes = player.get("minutes") or 0
    cost = (player.get("now_cost") or 0) / 10.0
    points_per_game = player.get("points_per_game") or 0.0
    value = (points_per_game / cost) if cost else 0.0
    xgi = player.get("expected_goal_involvements") or 0.0
    xgi90 = (xgi / minutes * 90.0) if minutes else 0.0
    ict = player.get("ict_index") or 0.0
    ict_per_game = (ict / (minutes / 90.0)) if minutes else 0.0
    difficulties = fixture_difficulties(
        store, player["team"], from_event, weeks
    )
    ease = (
        6.0 - sum(difficulties) / len(difficulties)
        if difficulties else None
    )
    return {
        "player": player,
        "form": player.get("form") or 0.0,
        "points_per_game": points_per_game,
        "cost": cost,
        "value": value,
        "xgi90": xgi90,
        "ict_per_game": ict_per_game,
        "ease": ease,
        "fixtures_found": len(difficulties),
        "fixtures_wanted": weeks,
        "congested": is_congested(store, player["team"], from_event),
        "status": player.get("status") or "a",
        "news": (player.get("news") or "").strip(),
    }


def scout_score(metrics):
    """The ranking score. Ease defaults to neutral (3.0) when a team
    has no fixtures in the window, so a blank gameweek neither helps
    nor punishes a player on its own."""
    ease = metrics["ease"] if metrics["ease"] is not None else 3.0
    return (
        2.0 * metrics["form"]
        + 10.0 * metrics["value"]
        + 2.0 * ease
        + 8.0 * metrics["xgi90"]
        + 0.15 * min(metrics["ict_per_game"], 20.0)
    )


def reason(metrics):
    """One-line explanation of why a player ranks where it does."""
    player = metrics["player"]
    parts = ["form %.1f" % metrics["form"]]
    if metrics["value"]:
        parts.append("£%.1fm (%.2f pts/£m)" % (metrics["cost"], metrics["value"]))
    if metrics["ease"] is not None:
        parts.append("fixtures ease %.1f" % metrics["ease"])
    if metrics["xgi90"] > 0.05:
        parts.append("%.2f xGI/90" % metrics["xgi90"])
    if metrics["fixtures_found"] < metrics["fixtures_wanted"]:
        parts.append("blank in next %d" % metrics["fixtures_wanted"])
    if metrics["congested"]:
        parts.append("congested fixtures")
    if metrics["status"] != "a":
        parts.append(metrics["news"] or "not available")
    return "%s — %s" % (player["web_name"], ", ".join(parts))


def scout(store, from_event, position=None, max_price=None,
          limit=20, weeks=3, min_minutes=MIN_MINUTES):
    """Ranked scout list.

    Injured players (status 'i') are excluded; doubtful and other
    non-available players stay in with their status shown. Players
    need at least min_minutes played to rank.
    """
    wanted_type = None
    if position:
        wanted_type = POSITION_IDS.get(position.upper())
        if wanted_type is None:
            raise ValueError("Unknown position: %s" % position)
    results = []
    for player in store.players():
        if wanted_type and player["element_type"] != wanted_type:
            continue
        if max_price is not None and player["now_cost"] / 10.0 > max_price:
            continue
        if (player.get("minutes") or 0) < min_minutes:
            continue
        if (player.get("status") or "a") == "i":
            continue
        metrics = player_metrics(store, player, from_event, weeks=weeks)
        metrics["score"] = scout_score(metrics)
        metrics["reason"] = reason(metrics)
        results.append(metrics)
    results.sort(key=lambda m: m["score"], reverse=True)
    return results[:limit]
