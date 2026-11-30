"""Tests for the team config: snapshot matching and entry-ID fallback."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fpl.config import (
    chips_from_history,
    free_transfers_from_history,
    load_config,
    match_snapshot_player,
    normalize_name,
    resolve_squad,
    resolve_team_info,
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

    def __init__(self, picks=None, fail=False, entry=None, history=None):
        self.picks = picks
        self.fail = fail
        self.entry_data = entry
        self.history_data = history

    def entry_picks(self, entry_id, gameweek):
        if self.fail:
            raise RuntimeError("network down")
        return {"picks": self.picks or []}

    def entry(self, entry_id):
        if self.fail:
            raise RuntimeError("network down")
        return self.entry_data or {"last_deadline_bank": 0}

    def entry_history(self, entry_id):
        if self.fail:
            raise RuntimeError("network down")
        return self.history_data or {"current": [], "chips": []}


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
            self.assertEqual(source, "live")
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


def _history(events, chips=None):
    """A history payload: events is a list of (event, transfers, cost)."""
    return {
        "current": [
            {"event": gw, "event_transfers": t, "event_transfers_cost": c}
            for gw, t, c in events
        ],
        "chips": chips or [],
    }


class TestTeamInfo(unittest.TestCase):
    def _config(self):
        return {
            "entry_id": 522419,
            "bank": 0.0,
            "free_transfers": 0,
            "chips": {},
            "squad": [
                {"web_name": "Thomas", "team": "COV", "position": "DEF",
                 "cost": 4.0},
                {"web_name": "N. Jackson", "team": "ARS", "position": "FWD",
                 "cost": 7.0},
            ],
        }

    def test_live_bank_chips_and_free_transfers(self):
        # Transfer history mirroring a real season: one free transfer a
        # week, banked up to five, none spent beyond the free ones.
        events = [
            (1, 1, 0), (2, 0, 0), (3, 0, 0), (4, 1, 0), (5, 0, 0),
            (6, 0, 0), (7, 0, 0), (8, 0, 0), (9, 4, 0), (10, 0, 0),
            (11, 0, 0), (12, 3, 0),
        ]
        chips = [
            {"name": "freehit", "event": 4},
            {"name": "wildcard", "event": 6},
        ]
        api = FakeApi(
            picks=[{"element": 173, "position": 3, "is_captain": False,
                    "is_vice_captain": False}],
            entry={"last_deadline_bank": 33},
            history=_history(events, chips),
        )
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            info = resolve_team_info(store, self._config(), api)
            self.assertEqual(info["source"], "live")
            self.assertEqual(info["bank"], 3.3)
            self.assertEqual(info["free_transfers"], 2)
            self.assertEqual(info["chips"]["free_hit"], "used GW4")
            self.assertEqual(info["chips"]["wildcard"], "used GW6")
            self.assertEqual(info["chips"]["bench_boost"], "available")
            self.assertEqual(info["chips"]["triple_captain"], "available")
            store.close()

    def test_free_transfers_derivation(self):
        self.assertEqual(free_transfers_from_history({"current": []}), 1)
        # Six quiet weeks bank up to the five-transfer cap.
        quiet = [(gw, 0, 0) for gw in range(1, 7)]
        self.assertEqual(
            free_transfers_from_history(_history(quiet)), 5)
        # Two transfers in week one, one of them costing four points.
        self.assertEqual(
            free_transfers_from_history(_history([(1, 2, 4)])), 1)
        # A minus-four week spends a banked transfer: two banked by
        # GW3, three available, two free used, one banked — so two free
        # for GW4.
        spent = [(1, 0, 0), (2, 0, 0), (3, 3, 4)]
        self.assertEqual(
            free_transfers_from_history(_history(spent)), 2)

    def test_chips_from_history(self):
        chips = chips_from_history(_history(
            [], [{"name": "bbench", "event": 9}]))
        self.assertEqual(chips["bench_boost"], "used GW9")
        self.assertEqual(chips["wildcard"], "available")
        self.assertEqual(
            chips_from_history({"current": [], "chips": None})["free_hit"],
            "available",
        )

    def test_live_fetch_failure_keeps_config_values(self):
        config = self._config()
        config["bank"] = 1.5
        config["free_transfers"] = 1
        config["chips"] = {"wildcard": "used GW6"}
        api = FakeApi(fail=True)
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            info = resolve_team_info(store, config, api)
            self.assertEqual(info["source"], "snapshot")
            self.assertEqual(info["bank"], 1.5)
            self.assertEqual(info["free_transfers"], 1)
            self.assertEqual(info["chips"], {"wildcard": "used GW6"})
            store.close()

    def test_snapshot_keeps_config_values(self):
        config = self._config()
        config["entry_id"] = None
        config["bank"] = 2.0
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            info = resolve_team_info(store, config, None)
            self.assertEqual(info["source"], "snapshot")
            self.assertEqual(info["bank"], 2.0)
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
