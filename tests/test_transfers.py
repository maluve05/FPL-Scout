"""Tests for transfer rule enforcement and sell ranking."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fpl.transfers import (
    sell_score,
    validate_squad,
    validate_transfer,
)


def _player(player_id, team, element_type, cost, status="a"):
    return {
        "id": player_id,
        "web_name": "P%d" % player_id,
        "team": team,
        "element_type": element_type,
        "now_cost": int(cost * 10),
        "status": status,
        "total_points": 50,
        "form": 5.0,
    }


def _entry(player, short):
    return {
        "web_name": player["web_name"],
        "team_short": short,
        "position": {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}[player["element_type"]],
        "player": player,
    }


def _legal_squad():
    """2 GK, 5 DEF, 5 MID, 3 FWD; max 3 per club (teams 1-4)."""
    squad = []
    player_id = 1
    # team 1: 3 players, team 2: 3, team 3: 3, team 4: 3, team 5: 3
    plan = [
        (1, 1), (1, 1),  # GK x2 (team 1)
        (2, 1), (2, 2), (2, 2), (2, 3), (2, 3),  # DEF x5
        (3, 3), (3, 4), (3, 4), (3, 4), (3, 5),  # MID x5
        (4, 5), (4, 5), (4, 2),  # FWD x3
    ]
    for element_type, team in plan:
        squad.append(
            _entry(_player(player_id, team, element_type, 5.0), "T%d" % team)
        )
        player_id += 1
    return squad


class TestValidateTransfer(unittest.TestCase):
    def setUp(self):
        self.squad = _legal_squad()

    def test_legal_swap(self):
        outgoing = self.squad[7]["player"]  # a MID from team 3
        incoming = _player(99, 6, 3, 5.0)  # MID, new team, £5.0m
        ok, reasons = validate_transfer(self.squad, outgoing, incoming, 3.3)
        self.assertTrue(ok, reasons)
        self.assertEqual(reasons, [])

    def test_over_budget(self):
        outgoing = self.squad[7]["player"]  # MID £5.0m
        incoming = _player(99, 6, 3, 9.0)  # £9.0m > 5.0 + 3.3
        ok, reasons = validate_transfer(self.squad, outgoing, incoming, 3.3)
        self.assertFalse(ok)
        self.assertTrue(any("£9.0m" in r for r in reasons))

    def test_at_budget_limit_is_ok(self):
        outgoing = self.squad[7]["player"]  # MID £5.0m
        incoming = _player(99, 6, 3, 8.3)  # exactly 5.0 + 3.3
        ok, reasons = validate_transfer(self.squad, outgoing, incoming, 3.3)
        self.assertTrue(ok, reasons)

    def test_wrong_position(self):
        outgoing = self.squad[7]["player"]  # MID
        incoming = _player(99, 6, 4, 5.0)  # FWD
        ok, reasons = validate_transfer(self.squad, outgoing, incoming, 3.3)
        self.assertFalse(ok)
        self.assertIn("different positions", reasons)

    def test_already_owned(self):
        outgoing = self.squad[7]["player"]
        incoming = self.squad[0]["player"]  # a GK already in the squad
        ok, reasons = validate_transfer(self.squad, outgoing, incoming, 3.3)
        self.assertFalse(ok)
        self.assertIn("already in the squad", reasons)

    def test_four_from_one_club(self):
        # Team 3 already has 3 players; incoming is from team 3,
        # outgoing is from team 4.
        outgoing = self.squad[8]["player"]  # MID from team 4
        incoming = _player(99, 3, 3, 5.0)
        ok, reasons = validate_transfer(self.squad, outgoing, incoming, 3.3)
        self.assertFalse(ok)
        self.assertTrue(any("4 players" in r for r in reasons))

    def test_same_club_swap_is_ok(self):
        # Outgoing is from team 3 (which has 3); incoming also team 3:
        # the count stays at 3.
        outgoing = self.squad[5]["player"]  # DEF from team 3
        incoming = _player(99, 3, 2, 5.0)
        ok, reasons = validate_transfer(self.squad, outgoing, incoming, 3.3)
        self.assertTrue(ok, reasons)

    def test_injured_incoming(self):
        outgoing = self.squad[7]["player"]
        incoming = _player(99, 6, 3, 5.0, status="i")
        ok, reasons = validate_transfer(self.squad, outgoing, incoming, 3.3)
        self.assertFalse(ok)
        self.assertTrue(any("injured" in r for r in reasons))


class TestValidateSquad(unittest.TestCase):
    def test_legal_squad(self):
        self.assertEqual(validate_squad(_legal_squad()), [])

    def test_four_from_one_club(self):
        squad = _legal_squad()
        # Move a team-5 MID to team 1 (which already has 3).
        squad[10]["player"]["team"] = 1
        problems = validate_squad(squad)
        self.assertTrue(any("max 3" in p for p in problems))

    def test_wrong_position_counts(self):
        squad = _legal_squad()
        squad[0]["player"]["element_type"] = 2  # a GK becomes a DEF
        problems = validate_squad(squad)
        self.assertTrue(any("position 1" in p for p in problems))
        self.assertTrue(any("position 2" in p for p in problems))

    def test_fourteen_players(self):
        squad = _legal_squad()[:14]
        problems = validate_squad(squad)
        self.assertTrue(any("14 players" in p for p in problems))


class TestSellScore(unittest.TestCase):
    def test_injured_outranks_cold(self):
        injured = {"status": "i", "form": 5.0, "ease": 3.0, "news": ""}
        cold = {"status": "a", "form": 0.5, "ease": 1.0, "news": ""}
        self.assertGreater(sell_score(injured), sell_score(cold))

    def test_hard_fixtures_raise_score(self):
        easy = {"status": "a", "form": 5.0, "ease": 5.0, "news": ""}
        hard = {"status": "a", "form": 5.0, "ease": 1.0, "news": ""}
        self.assertGreater(sell_score(hard), sell_score(easy))


if __name__ == "__main__":
    unittest.main()
