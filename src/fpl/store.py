"""Local SQLite cache for FPL data.

The cache holds the bootstrap (players, teams, gameweeks) and the
fixture list, so every command works offline after a refresh. Only
api.py talks to the network; everything else reads from here.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

# Player columns kept from the bootstrap, with their SQLite types.
# Numeric fields that arrive as strings (form, points_per_game, ...)
# are converted to REAL on the way in; anything unparseable is None.
PLAYER_COLUMNS = {
    "id": "INTEGER PRIMARY KEY",
    "web_name": "TEXT",
    "first_name": "TEXT",
    "second_name": "TEXT",
    "team": "INTEGER",
    "element_type": "INTEGER",
    "now_cost": "INTEGER",
    "total_points": "INTEGER",
    "form": "REAL",
    "points_per_game": "REAL",
    "selected_by_percent": "REAL",
    "status": "TEXT",
    "news": "TEXT",
    "chance_of_playing_next_round": "INTEGER",
    "chance_of_playing_this_round": "INTEGER",
    "minutes": "INTEGER",
    "goals_scored": "INTEGER",
    "assists": "INTEGER",
    "clean_sheets": "INTEGER",
    "goals_conceded": "INTEGER",
    "own_goals": "INTEGER",
    "penalties_saved": "INTEGER",
    "penalties_missed": "INTEGER",
    "yellow_cards": "INTEGER",
    "red_cards": "INTEGER",
    "saves": "INTEGER",
    "bonus": "INTEGER",
    "bps": "INTEGER",
    "influence": "REAL",
    "creativity": "REAL",
    "threat": "REAL",
    "ict_index": "REAL",
    "expected_goals": "REAL",
    "expected_assists": "REAL",
    "expected_goal_involvements": "REAL",
    "expected_goals_conceded": "REAL",
    "starts": "INTEGER",
    "transfers_in": "INTEGER",
    "transfers_out": "INTEGER",
    "transfers_in_event": "INTEGER",
    "transfers_out_event": "INTEGER",
    "value_form": "REAL",
    "value_season": "REAL",
    "dreamteam_count": "INTEGER",
    "ep_next": "REAL",
    "ep_this": "REAL",
}

REAL_COLUMNS = {
    "form", "points_per_game", "selected_by_percent", "influence",
    "creativity", "threat", "ict_index", "expected_goals",
    "expected_assists", "expected_goal_involvements",
    "expected_goals_conceded", "value_form", "value_season",
    "ep_next", "ep_this",
}


def _to_real(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class Store:
    """SQLite cache at <root>/data/fpl.db."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        player_cols = ", ".join(
            "%s %s" % (name, typ) for name, typ in PLAYER_COLUMNS.items()
        )
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE IF NOT EXISTS teams (
                id INTEGER PRIMARY KEY,
                name TEXT,
                short_name TEXT,
                strength_overall_home INTEGER,
                strength_overall_away INTEGER,
                strength_attack_home INTEGER,
                strength_attack_away INTEGER,
                strength_defence_home INTEGER,
                strength_defence_away INTEGER
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY,
                name TEXT,
                is_current INTEGER,
                is_next INTEGER,
                deadline_time TEXT,
                finished INTEGER,
                average_entry_score INTEGER,
                most_captained INTEGER,
                top_element INTEGER
            );
            CREATE TABLE IF NOT EXISTS players (%s);
            CREATE TABLE IF NOT EXISTS fixtures (
                id INTEGER PRIMARY KEY,
                code INTEGER,
                event INTEGER,
                finished INTEGER,
                kickoff_time TEXT,
                team_h INTEGER,
                team_a INTEGER,
                team_h_score INTEGER,
                team_a_score INTEGER,
                team_h_difficulty INTEGER,
                team_a_difficulty INTEGER,
                started INTEGER,
                minutes INTEGER
            );
            """
            % player_cols
        )
        self.conn.commit()

    # -- writes ---------------------------------------------------------

    def set_meta(self, key, value):
        self.conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
            (key, str(value)),
        )
        self.conn.commit()

    def get_meta(self, key):
        row = self.conn.execute(
            "SELECT value FROM meta WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else None

    def upsert_bootstrap(self, data):
        """Store teams, gameweeks and players from bootstrap-static."""
        teams = [
            (
                t.get("id"),
                t.get("name"),
                t.get("short_name"),
                t.get("strength_overall_home"),
                t.get("strength_overall_away"),
                t.get("strength_attack_home"),
                t.get("strength_attack_away"),
                t.get("strength_defence_home"),
                t.get("strength_defence_away"),
            )
            for t in data.get("teams", [])
        ]
        self.conn.executemany(
            "INSERT OR REPLACE INTO teams VALUES (?,?,?,?,?,?,?,?,?)", teams
        )
        events = [
            (
                e.get("id"),
                e.get("name"),
                1 if e.get("is_current") else 0,
                1 if e.get("is_next") else 0,
                e.get("deadline_time"),
                1 if e.get("finished") else 0,
                e.get("average_entry_score"),
                e.get("most_captained"),
                e.get("top_element"),
            )
            for e in data.get("events", [])
        ]
        self.conn.executemany(
            "INSERT OR REPLACE INTO events VALUES (?,?,?,?,?,?,?,?,?)", events
        )
        cols = list(PLAYER_COLUMNS)
        placeholders = ", ".join("?" for _ in cols)
        rows = []
        for p in data.get("elements", []):
            row = []
            for col in cols:
                value = p.get(col)
                if col in REAL_COLUMNS:
                    row.append(_to_real(value))
                elif PLAYER_COLUMNS[col] == "INTEGER":
                    row.append(_to_int(value))
                else:
                    row.append(value)
            rows.append(tuple(row))
        self.conn.executemany(
            "INSERT OR REPLACE INTO players (%s) VALUES (%s)"
            % (", ".join(cols), placeholders),
            rows,
        )
        self.set_meta(
            "fetched_at", datetime.now(timezone.utc).isoformat()
        )
        self.conn.commit()
        return len(teams), len(events), len(rows)

    def upsert_fixtures(self, fixtures):
        rows = [
            (
                f.get("id"),
                f.get("code"),
                f.get("event"),
                1 if f.get("finished") else 0,
                f.get("kickoff_time"),
                f.get("team_h"),
                f.get("team_a"),
                f.get("team_h_score"),
                f.get("team_a_score"),
                f.get("team_h_difficulty"),
                f.get("team_a_difficulty"),
                1 if f.get("started") else 0,
                f.get("minutes"),
            )
            for f in fixtures
        ]
        self.conn.executemany(
            "INSERT OR REPLACE INTO fixtures VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        self.conn.commit()
        return len(rows)

    # -- reads ----------------------------------------------------------

    def _rows(self, sql, params=()):
        return [dict(r) for r in self.conn.execute(sql, params)]

    def _one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def players(self):
        return self._rows("SELECT * FROM players")

    def player_by_id(self, player_id):
        return self._one("SELECT * FROM players WHERE id = ?", (player_id,))

    def players_by_name(self, web_name):
        return self._rows(
            "SELECT * FROM players WHERE lower(web_name) = lower(?)",
            (web_name,),
        )

    def teams(self):
        return self._rows("SELECT * FROM teams ORDER BY short_name")

    def team_by_id(self, team_id):
        return self._one("SELECT * FROM teams WHERE id = ?", (team_id,))

    def team_by_short(self, short_name):
        return self._one(
            "SELECT * FROM teams WHERE lower(short_name) = lower(?)",
            (short_name,),
        )

    def events(self):
        return self._rows("SELECT * FROM events ORDER BY id")

    def current_event(self):
        return self._one("SELECT * FROM events WHERE is_current = 1")

    def next_event(self):
        return self._one("SELECT * FROM events WHERE is_next = 1")

    def fixtures(self):
        return self._rows("SELECT * FROM fixtures ORDER BY event, kickoff_time")

    def fixtures_for_event(self, event_id):
        return self._rows(
            "SELECT * FROM fixtures WHERE event = ? ORDER BY kickoff_time",
            (event_id,),
        )

    def upcoming_fixtures(self, team_id, from_event, limit=5):
        """Unfinished fixtures for a team from a gameweek onwards."""
        return self._rows(
            """
            SELECT * FROM fixtures
            WHERE event >= ? AND finished = 0
              AND (team_h = ? OR team_a = ?)
            ORDER BY event, kickoff_time
            LIMIT ?
            """,
            (from_event, team_id, team_id, limit),
        )

    def close(self):
        self.conn.close()
