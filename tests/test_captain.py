"""Tests for captain scoring."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fpl.captain import captain_picks, captain_score
from fpl.store import Store


def _player(player_id, team, form, xgi, minutes=900):
    return {
        "id": player_id,
        "web_name": "P%d" % player_id,
        "team": team,
        "element_type": 3,
        "now_cost": 60,
        "total_points": 50,
        "form": form,
        "points_per_game": 5.0,
        "status": "a",
        "news": "",
        "minutes": minutes,
        "expected_goal_involvements": xgi,
        "ict_index": 50.0,
    }


class TestCaptainScore(unittest.TestCase):
    def test_easy_fixture_beats_hard(self):
        metrics = {"form": 5.0, "xgi90": 0.5}
        easy = captain_score(metrics, 2)
        hard = captain_score(metrics, 5)
        # easy: (5+1) * 4/3 + 1 = 9.0; hard: (5+1) * 1/3 + 1 = 3.0
        self.assertAlmostEqual(easy, 9.0)
        self.assertAlmostEqual(hard, 3.0)
        self.assertGreater(easy, hard)

    def test_blank_scores_zero(self):
        metrics = {"form": 8.0, "xgi90": 1.0}
        self.assertEqual(captain_score(metrics, None), 0.0)


class TestCaptainPicks(unittest.TestCase):
    def _store(self, tmp):
        store = Store(os.path.join(tmp, "test.db"))
        store.upsert_bootstrap(
            {
                "teams": [
                    {"id": 1, "name": "Alpha", "short_name": "ALP"},
                    {"id": 2, "name": "Beta", "short_name": "BET"},
                ],
                "events": [
                    {"id": 13, "name": "Gameweek 13", "is_current": False,
                     "is_next": True, "deadline_time": "2026-12-01T18:30:00Z",
                     "finished": False},
                ],
                "elements": [
                    _player(1, 1, 7.0, 4.5),   # in form, easy fixture
                    _player(2, 2, 7.0, 4.5),   # in form, hard fixture
                    _player(3, 1, 1.0, 0.5),   # cold
                ],
            }
        )
        store.upsert_fixtures([
            {"id": 1, "code": 1, "event": 13, "finished": False,
             "kickoff_time": "2026-12-02T20:00:00Z", "team_h": 1, "team_a": 2,
             "team_h_difficulty": 2, "team_a_difficulty": 5,
             "started": False, "minutes": 0},
        ])
        return store

    def test_easy_fixture_player_ranks_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store(tmp)
            squad = [
                {"web_name": "P1", "team_short": "ALP", "position": "MID",
                 "player": store.player_by_id(1)},
                {"web_name": "P2", "team_short": "BET", "position": "MID",
                 "player": store.player_by_id(2)},
                {"web_name": "P3", "team_short": "ALP", "position": "MID",
                 "player": store.player_by_id(3)},
            ]
            picks = captain_picks(store, squad, 13)
            self.assertEqual(picks[0]["player"]["web_name"], "P1")
            # The reason names the opponent: P1 (ALP) hosts BET, P2
            # (BET) travels to ALP.
            self.assertIn("BET (home)", picks[0]["captain_reason"])
            self.assertIn("ALP (away)", picks[1]["captain_reason"])
            store.close()

    def test_blank_player_scores_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store(tmp)
            # P2's team BET has a fixture (away at ALP), so give P3 a
            # team with no fixture by removing all fixtures.
            store.conn.execute("DELETE FROM fixtures")
            store.conn.commit()
            squad = [
                {"web_name": "P1", "team_short": "ALP", "position": "MID",
                 "player": store.player_by_id(1)},
            ]
            picks = captain_picks(store, squad, 13)
            self.assertEqual(picks[0]["captain_score"], 0.0)
            self.assertIn("no fixture", picks[0]["captain_reason"])
            store.close()


if __name__ == "__main__":
    unittest.main()
