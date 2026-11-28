"""Tests for fixture runs, blank/double detection and ordering."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fpl.fixtures import best_runs, format_run, team_runs, worst_runs
from fpl.store import Store


def _store(tmp):
    store = Store(os.path.join(tmp, "test.db"))
    store.upsert_bootstrap(
        {
            "teams": [
                {"id": 1, "name": "Alpha", "short_name": "ALP"},
                {"id": 2, "name": "Beta", "short_name": "BET"},
            ],
            "events": [
                {"id": i, "name": "Gameweek %d" % i, "is_current": i == 13,
                 "is_next": i == 14, "deadline_time": None, "finished": False}
                for i in range(13, 18)
            ],
            "elements": [],
        }
    )
    return store


def _fixture(fixture_id, event, team_h, team_a, diff_h, diff_a):
    return {
        "id": fixture_id,
        "code": fixture_id,
        "event": event,
        "finished": False,
        "kickoff_time": "2026-12-02T20:00:00Z",
        "team_h": team_h,
        "team_a": team_a,
        "team_h_difficulty": diff_h,
        "team_a_difficulty": diff_a,
        "started": False,
        "minutes": 0,
    }


class TestTeamRuns(unittest.TestCase):
    def test_blank_and_double_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(os.path.join(tmp, "test.db"))
            store.upsert_bootstrap(
                {
                    "teams": [
                        {"id": 1, "name": "Alpha", "short_name": "ALP"},
                        {"id": 2, "name": "Beta", "short_name": "BET"},
                        {"id": 3, "name": "Gamma", "short_name": "GAM"},
                        {"id": 4, "name": "Delta", "short_name": "DEL"},
                    ],
                    "events": [
                        {"id": i, "name": "Gameweek %d" % i,
                         "is_current": i == 13, "is_next": False,
                         "deadline_time": None, "finished": False}
                        for i in range(13, 18)
                    ],
                    "elements": [],
                }
            )
            fixtures = [
                # GW13: ALP plays twice (double), DEL blanks.
                _fixture(1, 13, 1, 2, 2, 4),
                _fixture(2, 13, 1, 3, 2, 3),
                # GW14: everyone plays once.
                _fixture(3, 14, 1, 4, 2, 3),
                _fixture(4, 14, 2, 3, 3, 3),
                # GW15: BET plays twice (double), ALP blanks.
                _fixture(5, 15, 2, 3, 2, 4),
                _fixture(6, 15, 2, 4, 3, 3),
                # GW16: everyone plays once.
                _fixture(7, 16, 1, 2, 2, 4),
                _fixture(8, 16, 3, 4, 3, 3),
                # GW17: everyone plays once.
                _fixture(9, 17, 1, 3, 2, 3),
                _fixture(10, 17, 2, 4, 3, 3),
            ]
            store.upsert_fixtures(fixtures)
            runs = {r["team"]["short_name"]: r for r in team_runs(store, 13, weeks=5)}
            self.assertEqual(runs["ALP"]["doubles"], [13])
            self.assertEqual(runs["ALP"]["blanks"], [15])
            self.assertEqual(runs["BET"]["doubles"], [15])
            self.assertEqual(runs["BET"]["blanks"], [])
            self.assertEqual(runs["GAM"]["doubles"], [])
            self.assertEqual(runs["GAM"]["blanks"], [])
            self.assertEqual(runs["DEL"]["blanks"], [13])
            store.close()

    def test_average_difficulty_and_ordering(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            store.upsert_fixtures([
                _fixture(1, 13, 1, 2, 2, 4),
                _fixture(2, 14, 2, 1, 4, 5),
                _fixture(3, 15, 1, 2, 2, 4),
                _fixture(4, 16, 2, 1, 4, 5),
                _fixture(5, 17, 1, 2, 2, 4),
            ])
            runs = team_runs(store, 13, weeks=5)
            by_team = {r["team"]["short_name"]: r for r in runs}
            # ALP: home d2 x3, away d5 x2 -> avg (2+5+2+5+2)/5 = 3.2
            self.assertAlmostEqual(by_team["ALP"]["avg_difficulty"], 3.2)
            # BET: away d4 x3, home d4 x2 -> avg 4.0
            self.assertAlmostEqual(by_team["BET"]["avg_difficulty"], 4.0)
            self.assertEqual(best_runs(runs)[0]["team"]["short_name"], "ALP")
            self.assertEqual(worst_runs(runs)[0]["team"]["short_name"], "BET")
            store.close()

    def test_format_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store(tmp)
            store.upsert_fixtures([
                _fixture(1, 13, 1, 2, 2, 4),
                _fixture(2, 14, 2, 1, 4, 5),
            ])
            runs = team_runs(store, 13, weeks=2)
            by_team = {r["team"]["short_name"]: r for r in runs}
            self.assertEqual(format_run(by_team["ALP"]), "BET (H) d2, BET (A) d5")
            store.close()


if __name__ == "__main__":
    unittest.main()
