"""Fixture difficulty for the next few gameweeks.

For every club: the next fixtures with opponent, home/away and
difficulty (1-5, lower is easier), the average difficulty of the run,
and whether the club blanks (0 fixtures) or doubles (2 fixtures) in
any gameweek in the window. Fixture data covers Premier League games
only — European and cup games are not in the FPL feed.
"""

from collections import defaultdict


def team_runs(store, from_event, weeks=5):
    """One entry per club: fixtures, average difficulty, blanks and
    doubles in the window."""
    events = [e["id"] for e in store.events() if e["id"] >= from_event]
    events = events[:weeks]
    fixtures_by_team_event = defaultdict(list)
    for fixture in store.fixtures():
        if fixture["event"] not in events:
            continue
        fixtures_by_team_event[(fixture["team_h"], fixture["event"])].append(fixture)
        fixtures_by_team_event[(fixture["team_a"], fixture["event"])].append(fixture)
    runs = []
    for team in store.teams():
        fixtures = []
        blanks = []
        doubles = []
        total_difficulty = 0
        count = 0
        for event_id in events:
            team_fixtures = fixtures_by_team_event.get(
                (team["id"], event_id), []
            )
            if not team_fixtures:
                blanks.append(event_id)
            if len(team_fixtures) > 1:
                doubles.append(event_id)
            for fixture in team_fixtures:
                home = fixture["team_h"] == team["id"]
                opponent_id = fixture["team_a"] if home else fixture["team_h"]
                opponent = store.team_by_id(opponent_id)
                difficulty = (
                    fixture["team_h_difficulty"] if home
                    else fixture["team_a_difficulty"]
                )
                fixtures.append(
                    {
                        "event": event_id,
                        "opponent": opponent["short_name"] if opponent else "?",
                        "home": home,
                        "difficulty": difficulty,
                    }
                )
                total_difficulty += difficulty
                count += 1
        runs.append(
            {
                "team": team,
                "fixtures": fixtures,
                "avg_difficulty": (
                    round(total_difficulty / count, 2) if count else None
                ),
                "blanks": blanks,
                "doubles": doubles,
            }
        )
    return runs


def best_runs(runs, limit=5):
    """Easiest fixture runs first (lowest average difficulty)."""
    ranked = [r for r in runs if r["avg_difficulty"] is not None]
    ranked.sort(key=lambda r: r["avg_difficulty"])
    return ranked[:limit]


def worst_runs(runs, limit=5):
    """Hardest fixture runs first."""
    ranked = [r for r in runs if r["avg_difficulty"] is not None]
    ranked.sort(key=lambda r: r["avg_difficulty"], reverse=True)
    return ranked[:limit]


def format_run(run):
    """Compact fixture list, e.g. 'BOU (H) d4, BRE (A) d4, MCI (A) d5'."""
    parts = []
    for fixture in run["fixtures"]:
        parts.append(
            "%s (%s) d%d"
            % (
                fixture["opponent"],
                "H" if fixture["home"] else "A",
                fixture["difficulty"],
            )
        )
    return ", ".join(parts)
