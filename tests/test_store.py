"""Tests for the SQLite cache round-trip."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fpl.store import Store


class TestStore(unittest.TestCase):
    def test_bootstrap_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(os.path.join(tmp, "test.db"))
            n_teams, n_events, n_players = store.upsert_bootstrap(
                {
                    "teams": [
                        {"id": 1, "name": "Arsenal", "short_name": "ARS",
                         "strength_overall_home": 4,
                         "strength_overall_away": 5,
                         "strength_attack_home": 0,
                         "strength_attack_away": 0,
                         "strength_defence_home": 0,
                         "strength_defence_away": 0},
                    ],
                    "events": [
                        {"id": 12, "name": "Gameweek 12", "is_current": True,
                         "is_next": False,
                         "deadline_time": "2026-11-27T18:30:00Z",
                         "finished": False, "average_entry_score": 11,
                         "most_captained": 411, "top_element": 339},
                        {"id": 13, "name": "Gameweek 13", "is_current": False,
                         "is_next": True,
                         "deadline_time": "2026-12-01T18:30:00Z",
                         "finished": False, "average_entry_score": 0,
                         "most_captained": None, "top_element": None},
                    ],
                    "elements": [
                        {"id": 411, "web_name": "Haaland", "team": 1,
                         "element_type": 4, "now_cost": 157,
                         "total_points": 72, "form": "1.5",
                         "points_per_game": "6.5",
                         "selected_by_percent": "75.4", "status": "a",
                         "news": "", "minutes": 1000,
                         "expected_goal_involvements": "9.01",
                         "ict_index": "97.0"},
                    ],
                }
            )
            self.assertEqual((n_teams, n_events, n_players), (1, 2, 1))
            self.assertEqual(store.current_event()["name"], "Gameweek 12")
            self.assertEqual(store.next_event()["id"], 13)
            player = store.player_by_id(411)
            self.assertEqual(player["web_name"], "Haaland")
            self.assertAlmostEqual(player["form"], 1.5)
            self.assertEqual(store.team_by_short("ARS")["name"], "Arsenal")
            self.assertEqual(store.team_by_short("ars")["name"], "Arsenal")
            store.close()

    def test_fixtures_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(os.path.join(tmp, "test.db"))
            store.upsert_bootstrap({"teams": [], "events": [], "elements": []})
            count = store.upsert_fixtures([
                {"id": 1, "code": 1, "event": 13, "finished": False,
                 "kickoff_time": "2026-12-02T20:00:00Z", "team_h": 1,
                 "team_a": 2, "team_h_difficulty": 2,
                 "team_a_difficulty": 4, "started": False, "minutes": 0},
            ])
            self.assertEqual(count, 1)
            upcoming = store.upcoming_fixtures(1, 13, limit=5)
            self.assertEqual(len(upcoming), 1)
            self.assertEqual(upcoming[0]["team_h_difficulty"], 2)
            self.assertEqual(len(store.fixtures_for_event(14)), 0)
            store.close()

    def test_meta_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(os.path.join(tmp, "test.db"))
            store.set_meta("fetched_at", "2026-11-28T23:00:00Z")
            self.assertEqual(store.get_meta("fetched_at"), "2026-11-28T23:00:00Z")
            self.assertIsNone(store.get_meta("missing"))
            store.close()

    def test_upsert_replaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(os.path.join(tmp, "test.db"))
            store.upsert_bootstrap(
                {"teams": [], "events": [],
                 "elements": [{"id": 1, "web_name": "A", "team": 1,
                               "element_type": 3, "now_cost": 50,
                               "total_points": 10, "form": "1.0",
                               "status": "a"}]}
            )
            store.upsert_bootstrap(
                {"teams": [], "events": [],
                 "elements": [{"id": 1, "web_name": "A", "team": 1,
                               "element_type": 3, "now_cost": 55,
                               "total_points": 20, "form": "2.0",
                               "status": "a"}]}
            )
            player = store.player_by_id(1)
            self.assertEqual(player["now_cost"], 55)
            self.assertEqual(player["total_points"], 20)
            self.assertEqual(len(store.players()), 1)
            store.close()


if __name__ == "__main__":
    unittest.main()
