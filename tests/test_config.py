"""Tests for the team config: snapshot matching and entry-ID fallback."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fpl.config import (
    load_config,
    match_snapshot_player,
    normalize_name,
    resolve_squad,
)
from fpl.store import Store


def _store(tmp):
    store = Store(os.path.join(tmp, "test.db"))
    store.upsert_bootstrap(
        {
            "teams": [
                {"id": 1, "name": "Coventry", "short_name": "COV"},
                {"id": 2, "name": "Hull", "short_name": "HUL"},
                {"id": 3, "name": "Arsenal", "short_name": "ARS"},
            ],
            "events": [
                {"id": 12, "name": "Gameweek 12", "is_current": True,
                 "is_next": False, "deadline_time": "2026-11-27T18:30:00Z",
                 "finished": False},
                {"id": 13, "name": "Gameweek 13", "is_current": False,
                 "is_next": True, "deadline_time": "2026-12-01T18:30:00Z",
                 "finished": False},
            ],
            "elements": [
                {"id": 173, "web_name": "Thomas", "team": 1,
                 "element_type": 2, "now_cost": 40, "status": "a"},
                {"id": 642, "web_name": "Thomas", "team": 2,
                 "element_type": 3, "now_cost": 55, "status": "a"},
                {"id": 166, "web_name": "N.Jackson", "team": 3,
                 "element_type": 4, "now_cost": 73, "status": "a"},
            ],
        }
    )
    return store


class FakeApi:
    """Stand-in for the FPL API client."""

    def __init__(self, picks=None, fail=False):
        self.picks = picks
        self.fail = fail

    def entry_picks(self, entry_id, gameweek):
        if self.fail:
            raise RuntimeError("network down")
        return {"picks": self.picks or []}


class TestNormalizeName(unittest.TestCase):
    def test_spelling_variants_match(self):
        # Spaces and full stops are stripped, so both spellings match.
        self.assertEqual(normalize_name("N. Jackson"), "njackson")
        self.assertEqual(normalize_name("N.Jackson"), "njackson")
        self.assertEqual(
            normalize_name("N. Jackson"), normalize_name("N.Jackson")
        )
        self.assertEqual(normalize_name("Groß"), "groß")


class TestMatchSnapshotPlayer(unittest.TestCase):
    def test_team_disambiguates_same_surname(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            # Two players called Thomas: COV (DEF) and HUL (MID).
            # The COV one is the match for team COV.
            player = match_snapshot_player(store, "Thomas", "COV")
            self.assertIsNotNone(player)
            self.assertEqual(player["id"], 173)
            player = match_snapshot_player(store, "Thomas", "HUL")
            self.assertEqual(player["id"], 642)
            store.close()

    def test_dotted_name_matches_api_spelling(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            player = match_snapshot_player(store, "N. Jackson", "ARS")
            self.assertIsNotNone(player)
            self.assertEqual(player["id"], 166)
            store.close()

    def test_unknown_player_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            self.assertIsNone(match_snapshot_player(store, "Nobody", "COV"))
            self.assertIsNone(match_snapshot_player(store, "Thomas", "XXX"))
            store.close()


class TestResolveSquad(unittest.TestCase):
    def _config(self):
        return {
            "entry_id": None,
            "bank": 3.3,
            "free_transfers": 0,
            "chips": {},
            "squad": [
                {"web_name": "Thomas", "team": "COV", "position": "DEF",
                 "cost": 4.0},
                {"web_name": "N. Jackson", "team": "ARS", "position": "FWD",
                 "cost": 7.0},
                {"web_name": "Ghost", "team": "COV", "position": "MID",
                 "cost": 5.0},
            ],
        }

    def test_snapshot_resolves_and_flags_unmatched(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            squad, source, notes = resolve_squad(store, self._config())
            self.assertEqual(source, "snapshot")
            self.assertEqual(len(squad), 3)
            self.assertEqual(squad[0]["player"]["id"], 173)
            self.assertEqual(squad[1]["player"]["id"], 166)
            self.assertIsNone(squad[2]["player"])
            self.assertTrue(any("Ghost" in n for n in notes))
            store.close()

    def test_entry_id_pulls_live_squad(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            config = self._config()
            config["entry_id"] = 1234567
            api = FakeApi(picks=[
                {"element": 173, "position": 3, "is_captain": False,
                 "is_vice_captain": False},
                {"element": 166, "position": 11, "is_captain": True,
                 "is_vice_captain": False},
            ])
            squad, source, notes = resolve_squad(store, config, api)
            self.assertEqual(source, "entry")
            self.assertEqual(len(squad), 2)
            self.assertEqual(squad[1]["web_name"], "N.Jackson")
            self.assertTrue(squad[1]["is_captain"])
            store.close()

    def test_entry_failure_falls_back_to_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            config = self._config()
            config["entry_id"] = 1234567
            squad, source, notes = resolve_squad(
                store, config, FakeApi(fail=True)
            )
            self.assertEqual(source, "snapshot")
            self.assertEqual(len(squad), 3)
            self.assertTrue(any("failed" in n for n in notes))
            store.close()

    def test_no_entry_id_uses_snapshot_without_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            squad, source, notes = resolve_squad(store, self._config(), None)
            self.assertEqual(source, "snapshot")
            store.close()


class TestLoadConfig(unittest.TestCase):
    def test_defaults_filled_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "team.yaml")
            Path(path).write_text("squad: []\n", encoding="utf-8")
            config = load_config(path)
            self.assertIsNone(config["entry_id"])
            self.assertEqual(config["bank"], 0.0)
            self.assertEqual(config["free_transfers"], 0)
            self.assertEqual(config["squad"], [])


if __name__ == "__main__":
    unittest.main()
