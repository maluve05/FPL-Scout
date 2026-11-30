"""Tests for the refresh and export guards: never publish bad data."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fpl import cli
from fpl.export import export
from fpl.store import Store


def _good_bootstrap():
    return {
        "teams": [{"id": 1, "name": "Arsenal", "short_name": "ARS"}],
        "events": [
            {"id": 12, "name": "Gameweek 12", "is_current": True,
             "is_next": False, "deadline_time": "2026-11-27T18:30:00Z",
             "finished": False},
            {"id": 13, "name": "Gameweek 13", "is_current": False,
             "is_next": True, "deadline_time": "2026-12-01T18:30:00Z",
             "finished": False},
        ],
        "elements": [{"id": i} for i in range(200)],
    }


def _good_fixtures():
    return [{"id": 1, "event": 13, "team_h": 1, "team_a": 1,
             "kickoff_time": "2026-12-02T20:00:00Z", "finished": False,
             "team_h_difficulty": 2, "team_a_difficulty": 2}]


class _FakeApiModule:
    def __init__(self, bootstrap, fixtures):
        self._bootstrap = bootstrap
        self._fixtures = fixtures

    def bootstrap_static(self):
        return self._bootstrap

    def fixtures(self):
        return self._fixtures


class TestRefreshGuard(unittest.TestCase):
    def test_empty_bootstrap_is_rejected(self):
        fake = _FakeApiModule({"teams": [], "events": [], "elements": []},
                              _good_fixtures())
        with mock.patch.object(cli, "api_mod", fake):
            with self.assertRaises(SystemExit):
                cli.cmd_refresh(None)

    def test_empty_fixtures_are_rejected(self):
        fake = _FakeApiModule(_good_bootstrap(), [])
        with mock.patch.object(cli, "api_mod", fake):
            with self.assertRaises(SystemExit):
                cli.cmd_refresh(None)

    def test_complete_data_passes_the_guard(self):
        fake = _FakeApiModule(_good_bootstrap(), _good_fixtures())
        with mock.patch.object(cli, "api_mod", fake):
            with mock.patch.object(cli, "_store") as store_mock:
                store = store_mock.return_value
                store.upsert_bootstrap.return_value = (200, 1, 2)
                store.upsert_fixtures.return_value = 1
                cli.cmd_refresh(None)
        store_mock.assert_called_once()


def _fake_store(tmp, minutes):
    store = Store(os.path.join(tmp, "test.db"))
    teams = [
        {"id": 1, "name": "Arsenal", "short_name": "ARS"},
        {"id": 2, "name": "Chelsea", "short_name": "CHE"},
        {"id": 3, "name": "Liverpool", "short_name": "LIV"},
    ]
    events = [
        {"id": 12, "name": "Gameweek 12", "is_current": True,
         "is_next": False, "deadline_time": "2026-11-27T18:30:00Z",
         "finished": False},
        {"id": 13, "name": "Gameweek 13", "is_current": False,
         "is_next": True, "deadline_time": "2026-12-01T18:30:00Z",
         "finished": False},
    ]
    positions = [1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 4, 4, 4]
    elements = []
    for i, pos in enumerate(positions):
        elements.append({
            "id": 100 + i,
            "web_name": "Player%d" % i,
            "team": teams[i % 3]["id"],
            "element_type": pos,
            "now_cost": 50,
            "status": "a",
            "form": 5.0,
            "total_points": 60,
            "points_per_game": 5.0,
            "minutes": minutes,
            "expected_goal_involvements": 3.0,
            "ict_index": 100.0,
        })
    store.upsert_bootstrap(
        {"teams": teams, "events": events, "elements": elements})
    store.upsert_fixtures([
        {"id": 1, "code": 1, "event": 13, "finished": False,
         "kickoff_time": "2026-12-02T20:00:00Z", "team_h": 1, "team_a": 2,
         "team_h_difficulty": 2, "team_a_difficulty": 2},
        {"id": 2, "code": 2, "event": 13, "finished": False,
         "kickoff_time": "2026-12-02T20:00:00Z", "team_h": 3, "team_a": 1,
         "team_h_difficulty": 2, "team_a_difficulty": 2},
    ])
    return store


def _config():
    return {
        "entry_id": None,
        "bank": 3.3,
        "free_transfers": 0,
        "chips": {},
        "squad": [
            {"name": "Player%d" % i,
             "team": ["ARS", "CHE", "LIV"][i % 3]}
            for i in range(15)
        ],
    }


class TestExportGuard(unittest.TestCase):
    def test_empty_scout_refuses_to_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _fake_store(tmp, minutes=0)
            out = Path(tmp) / "data.json"
            with self.assertRaises(ValueError):
                export(store, _config(), None, out)
            self.assertFalse(out.exists())

    def test_valid_export_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _fake_store(tmp, minutes=270)
            out = Path(tmp) / "data.json"
            data = export(store, _config(), None, out)
            self.assertTrue(out.exists())
            saved = json.loads(out.read_text())
            self.assertEqual(saved["meta"]["next_gameweek"], 13)
            self.assertEqual(len(saved["team"]["rows"]), 15)
            self.assertEqual(data["meta"]["team_source"], "snapshot")
            # The full player dump ships for the load-your-team view.
            self.assertEqual(len(saved["players"]), 15)
            first = saved["players"][0]
            for key in ("id", "name", "team", "position", "price",
                        "form", "value", "ease", "xgi90", "score",
                        "status", "reason", "next_fixture"):
                self.assertIn(key, first)
