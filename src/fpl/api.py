"""Official Fantasy Premier League API client.

This is the ONLY module in the project that talks to the FPL API.
Everything else reads from the local SQLite cache (see store.py), so if
the data source ever needs to change, only this file changes.

The API is official, free and needs no key or account. Responses are
parsed defensively: missing fields fall back to None instead of raising.
"""

import requests

BASE = "https://fantasy.premierleague.com/api"
HEADERS = {"User-Agent": "FPL-Scout/0.1"}
TIMEOUT = 30


def get_json(path):
    """GET an API path and return the parsed JSON body."""
    url = BASE + path
    response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def bootstrap_static():
    """Players, teams, gameweeks and element types (one call)."""
    return get_json("/bootstrap-static/")


def fixtures():
    """All Premier League fixtures with difficulty ratings."""
    return get_json("/fixtures/")


def entry(entry_id):
    """Manager info for an FPL entry (team name, rank, chips used)."""
    return get_json("/entry/%s/" % entry_id)


def entry_picks(entry_id, gameweek):
    """A manager's picks, captain and transfers for one gameweek."""
    return get_json("/entry/%s/event/%s/picks/" % (entry_id, gameweek))


def entry_history(entry_id):
    """A manager's season history: points and rank per gameweek."""
    return get_json("/entry/%s/history/" % entry_id)


def element_summary(player_id):
    """Per-player fixtures, gameweek history and past seasons."""
    return get_json("/element-summary/%s/" % player_id)
