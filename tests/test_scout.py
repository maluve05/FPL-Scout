"""Tests for the scout ranking maths."""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fpl.scout import (
    fixture_ease,
    is_congested,
    player_metrics,
    scout,
    scout_score,
)
from fpl.store import Store

import tempfile
import os


def _player(**overrides):
    player = {
        "id": 1,
        "web_name": "Test",
        "team": 1,
        "element_type": 3,
        "now_cost": 60,
        "total_points": 50,
        "form": "5.0",
        "points_per_game": "5.0",
        "selected_by_percent": "10.0",
        "status": "a",
        "news": "",
        "minutes": 900,
        "expected_goal_involvements": "4.50",
        "ict_index": "90.0",
    }
    player.update(overrides)
    return player


def _store_with_team(tmp):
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
            "elements": [],
        }
    )
    return store


def _fixture(fixture_id, event, team_h, team_a, diff_h, diff_a, days_ahead):
    kickoff = (
        datetime.now(timezone.utc) + timedelta(days=days_ahead)
    ).isoformat().replace("+00:00", "Z")
    return {
        "id": fixture_id,
        "code": fixture_id,
        "event": event,
        "finished": False,
        "kickoff_time": kickoff,
        "team_h": team_h,
        "team_a": team_a,
        "team_h_difficulty": diff_h,
        "team_a_difficulty": diff_a,
        "started": False,
        "minutes": 0,
    }


class TestScoutScore(unittest.TestCase):
    def test_score_maths(self):
        metrics = {
            "form": 5.0, "value": 1.0, "ease": 4.0,
            "xgi90": 0.5, "ict_per_game": 10.0,
        }
        # 2*5 + 10*1 + 2*4 + 8*0.5 + 0.15*10 = 33.5
        self.assertAlmostEqual(scout_score(metrics), 33.5)

    def test_ease_none_is_neutral(self):
        metrics = {
            "form": 0.0, "value": 0.0, "ease": None,
            "xgi90": 0.0, "ict_per_game": 0.0,
        }
        # No fixtures: ease defaults to 3.0 -> 2*3 = 6.0
        self.assertAlmostEqual(scout_score(metrics), 6.0)

    def test_ict_capped_at_20(self):
        low = {
            "form": 0.0, "value": 0.0, "ease": 3.0,
            "xgi90": 0.0, "ict_per_game": 20.0,
        }
        high = dict(low, ict_per_game=40.0)
        self.assertAlmostEqual(scout_score(low), scout_score(high))


class TestFixtureEase(unittest.TestCase):
    def test_average_difficulty(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_with_team(tmp)
            store.upsert_fixtures([
                _fixture(1, 13, 1, 2, 2, 4, 1),
                _fixture(2, 14, 2, 1, 3, 4, 5),
            ])
            # Team 1: home d2, away d4 -> avg 3 -> ease 3.0
            self.assertAlmostEqual(fixture_ease(store, 1, 13, 2), 3.0)
            store.close()

    def test_no_fixtures_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_with_team(tmp)
            self.assertIsNone(fixture_ease(store, 1, 13, 3))
            store.close()


class TestCongestion(unittest.TestCase):
    def test_three_in_a_week_is_congested(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_with_team(tmp)
            store.upsert_fixtures([
                _fixture(1, 13, 1, 2, 2, 4, 1),
                _fixture(2, 14, 1, 2, 2, 4, 3),
                _fixture(3, 15, 2, 1, 2, 4, 6),
            ])
            self.assertTrue(is_congested(store, 1, 13))
            store.close()

    def test_two_in_a_week_is_not_congested(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_with_team(tmp)
            store.upsert_fixtures([
                _fixture(1, 13, 1, 2, 2, 4, 1),
                _fixture(2, 14, 1, 2, 2, 4, 5),
            ])
            self.assertFalse(is_congested(store, 1, 13))
            store.close()

    def test_three_spread_out_is_not_congested(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = _store_with_team(tmp)
            store.upsert_fixtures([
                _fixture(1, 13, 1, 2, 2, 4, 1),
                _fixture(2, 14, 1, 2, 2, 4, 9),
                _fixture(3, 15, 2, 1, 2, 4, 17),
            ])
            self.assertFalse(is_congested(store, 1, 13))
            store.close()


class TestScoutFilters(unittest.TestCase):
    def _store_with_players(self, tmp):
        store = _store_with_team(tmp)
        store.upsert_bootstrap(
            {
                "teams": [],
                "events": [],
                "elements": [
                    _player(id=1, web_name="FitMid", element_type=3,
                            now_cost=60, form="6.0", status="a"),
                    _player(id=2, web_name="HurtMid", element_type=3,
                            now_cost=60, form="7.0", status="i"),
                    _player(id=3, web_name="CheapDef", element_type=2,
                            now_cost=45, form="5.0", status="a"),
                    _player(id=4, web_name="BenchWarmer", element_type=3,
                            now_cost=50, form="0.0", status="a",
                            minutes=10),
                    _player(id=5, web_name="PriceyMid", element_type=3,
                            now_cost=120, form="8.0", status="a"),
                ],
            }
        )
        store.upsert_fixtures([
            _fixture(1, 13, 1, 2, 3, 3, 1),
        ])
        return store

    def test_injured_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store_with_players(tmp)
            names = [m["player"]["web_name"] for m in scout(store, 13)]
            self.assertNotIn("HurtMid", names)
            self.assertIn("FitMid", names)
            store.close()

    def test_position_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store_with_players(tmp)
            names = [
                m["player"]["web_name"]
                for m in scout(store, 13, position="DEF")
            ]
            self.assertEqual(names, ["CheapDef"])
            store.close()

    def test_max_price_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store_with_players(tmp)
            names = [
                m["player"]["web_name"]
                for m in scout(store, 13, max_price=6.0)
            ]
            self.assertNotIn("PriceyMid", names)
            self.assertIn("FitMid", names)
            store.close()

    def test_min_minutes_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store_with_players(tmp)
            names = [m["player"]["web_name"] for m in scout(store, 13)]
            self.assertNotIn("BenchWarmer", names)
            store.close()

    def test_unknown_position_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store_with_players(tmp)
            with self.assertRaises(ValueError):
                scout(store, 13, position="STR")
            store.close()

    def test_metrics_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store_with_players(tmp)
            player = store.player_by_id(1)
            metrics = player_metrics(store, player, 13, weeks=3)
            # value = 5.0 ppg / £6.0m
            self.assertAlmostEqual(metrics["value"], 5.0 / 6.0)
            # xGI/90 = 4.50 / 900 * 90 = 0.45
            self.assertAlmostEqual(metrics["xgi90"], 0.45)
            # ICT/game = 90 / (900/90) = 9.0
            self.assertAlmostEqual(metrics["ict_per_game"], 9.0)
            store.close()


if __name__ == "__main__":
    unittest.main()
