"""Team configuration: the snapshot squad and the optional FPL entry ID.

The squad ships as a snapshot in config/team.yaml. When an entry ID is
set there, the live squad is pulled from the official FPL API instead;
when it is not set (or the API call fails), the snapshot is used. No
team data is ever invented: a snapshot player that cannot be matched
to a live player is reported as unmatched, not guessed.
"""

import yaml

POSITION_IDS = {"GK": 1, "DEF": 2, "MID": 3, "FWD": 4}
POSITION_NAMES = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}

# One free transfer per gameweek, banked up to four (empirical cap —
# see the free_transfers_from_history docstring).
MAX_BANKED_TRANSFERS = 4


def load_config(path):
    """Load config/team.yaml. Returns a dict with defaults filled in."""
    with open(path, "r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle) or {}
    config.setdefault("entry_id", None)
    config.setdefault("bank", 0.0)
    config.setdefault("free_transfers", 0)
    config.setdefault("chips", {})
    config.setdefault("squad", [])
    return config


def normalize_name(name):
    """Lowercase a name with spaces and full stops removed, so that
    'N. Jackson' and the API's 'N.Jackson' match."""
    if not name:
        return ""
    return name.lower().replace(" ", "").replace(".", "")


def match_snapshot_player(store, web_name, team_short):
    """Find the live player for a snapshot entry by name and club.

    Name alone is not enough (two players can share a surname), so the
    club must match too. Returns the player dict, or None.
    """
    team = store.team_by_short(team_short)
    if team is None:
        return None
    wanted = normalize_name(web_name)
    for player in store.players_by_name(web_name):
        if player["team"] == team["id"]:
            return player
    # Fall back to a normalized-name scan (handles spelling variants
    # such as 'N. Jackson' vs 'N.Jackson').
    for player in store.players():
        if (
            normalize_name(player["web_name"]) == wanted
            and player["team"] == team["id"]
        ):
            return player
    return None


def _squad_from_snapshot(store, config):
    squad = []
    unmatched = []
    for entry in config.get("squad", []):
        player = match_snapshot_player(
            store, entry.get("web_name"), entry.get("team")
        )
        squad.append(
            {
                "web_name": entry.get("web_name"),
                "team_short": entry.get("team"),
                "position": entry.get("position"),
                "cost_snapshot": entry.get("cost"),
                "player": player,
                "source": "snapshot",
                "is_captain": False,
                "is_vice_captain": False,
            }
        )
        if player is None:
            unmatched.append(entry.get("web_name"))
    return squad, unmatched


def _squad_from_entry(store, api, entry_id, gameweek):
    """Live squad from the API: picks for the given gameweek, mapped to
    cached players. Raises on API failure so the caller can fall back
    to the snapshot."""
    picks_data = api.entry_picks(entry_id, gameweek)
    picks = picks_data.get("picks", [])
    squad = []
    unmatched = []
    for pick in picks:
        player = store.player_by_id(pick.get("element"))
        if player is None:
            unmatched.append(pick.get("element"))
            continue
        team = store.team_by_id(player["team"])
        squad.append(
            {
                "web_name": player["web_name"],
                "team_short": team["short_name"] if team else None,
                "position": POSITION_NAMES.get(player["element_type"]),
                "cost_snapshot": player["now_cost"] / 10.0,
                "player": player,
                "source": "live",
                "is_captain": pick.get("is_captain", False),
                "is_vice_captain": pick.get("is_vice_captain", False),
            }
        )
    return squad, unmatched


def resolve_squad(store, config, api=None):
    """Return (squad, source, notes).

    source is 'live' when the squad was pulled from the API, or
    'snapshot' otherwise. notes lists anything the user should know
    (fallback used, players unmatched). Each squad entry carries the
    live player dict (or None when unmatched) plus its snapshot data.
    """
    entry_id = config.get("entry_id")
    notes = []
    if entry_id and api is not None:
        current = store.current_event()
        gameweek = current["id"] if current else 1
        try:
            squad, unmatched = _squad_from_entry(
                store, api, entry_id, gameweek
            )
            if unmatched:
                notes.append(
                    "Entry picks contained %d player id(s) not in the "
                    "cache; refresh and try again." % len(unmatched)
                )
            return squad, "live", notes
        except Exception as exc:  # noqa: BLE001 - fall back, never crash
            notes.append(
                "Live squad fetch failed (%s); using the snapshot "
                "squad instead." % exc
            )
    squad, unmatched = _squad_from_snapshot(store, config)
    if unmatched:
        notes.append(
            "Could not match to live data (left as snapshot only): "
            + ", ".join(str(name) for name in unmatched)
        )
    return squad, "snapshot", notes


CHIP_NAMES = {
    "freehit": "free_hit",
    "wildcard": "wildcard",
    "bbench": "bench_boost",
    "3xc": "triple_captain",
}


def chips_from_history(history):
    """Chips status from an entry history payload: used chips read
    'used GWn', the rest are available."""
    chips = {name: "available" for name in CHIP_NAMES.values()}
    for chip in history.get("chips", []) or []:
        name = CHIP_NAMES.get(chip.get("name"))
        if name:
            chips[name] = "used GW%d" % chip.get("event")
    return chips


def free_transfers_from_history(history):
    """Free transfers available for the next gameweek, rebuilt from the
    transfer history: one free transfer per gameweek, banked up to
    four, each extra transfer costing four points. Returns 1 when the
    history is empty (start of the season).

    The cap of four is empirical, not the published rule: the official
    rule says five, and the API field game_settings/max_extra_free_transfers
    is 4. The account this was built against behaves as if the effective
    max total is four — on 1 Dec 2026 the app showed 1 free transfer for
    GW13 where a cap of five would give 2.
    """
    current = history.get("current", []) or []
    if not current:
        return 1
    banked = 0
    for event in sorted(current, key=lambda e: e.get("event", 0)):
        available = min(MAX_BANKED_TRANSFERS, banked + 1)
        free_used = (
            event.get("event_transfers", 0)
            - event.get("event_transfers_cost", 0) // 4
        )
        banked = max(0, available - free_used)
    return min(MAX_BANKED_TRANSFERS, banked + 1)


def resolve_team_info(store, config, api=None):
    """Squad plus bank, free transfers and chips for the dashboard.

    Returns a dict with squad, source, notes, bank, free_transfers
    and chips. The live values come from the FPL API when an entry_id
    is set; any live fetch that fails falls back to the configured
    values and says so in notes.
    """
    squad, source, notes = resolve_squad(store, config, api)
    info = {
        "squad": squad,
        "source": source,
        "notes": notes,
        "bank": config.get("bank", 0.0),
        "free_transfers": config.get("free_transfers", 0),
        "chips": config.get("chips", {}),
    }
    entry_id = config.get("entry_id")
    if source == "live" and entry_id and api is not None:
        try:
            entry = api.entry(entry_id)
            info["bank"] = entry["last_deadline_bank"] / 10.0
        except Exception as exc:  # noqa: BLE001 - fall back, never crash
            notes.append(
                "Live bank fetch failed (%s); using the configured "
                "bank." % exc
            )
        try:
            history = api.entry_history(entry_id)
            info["chips"] = chips_from_history(history)
            info["free_transfers"] = free_transfers_from_history(history)
        except Exception as exc:  # noqa: BLE001 - fall back, never crash
            notes.append(
                "Live chips/history fetch failed (%s); using the "
                "configured values." % exc
            )
    return info
