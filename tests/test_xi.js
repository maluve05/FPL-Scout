/* Tests for the Starting XI & bench picker (docs/xi.js).
 * Run: node tests/test_xi.js — no dependencies.
 * Uses the real GW13 squad shape (15 players, 2 GK / 5 DEF /
 * 5 MID / 3 FWD) with fixed fixture difficulties so the tests
 * are deterministic.
 */
"use strict";

var XI = require("../docs/xi.js");
var D = require("../docs/decisions.js");

var failures = 0;
var passes = 0;

function test(name, fn) {
  try {
    fn();
    passes += 1;
    console.log("ok - " + name);
  } catch (err) {
    failures += 1;
    console.log("FAIL - " + name + ": " + err.message);
  }
}

function assert(cond, msg) {
  if (!cond) throw new Error(msg || "assertion failed");
}

function assertEqual(a, b, msg) {
  if (a !== b) {
    throw new Error((msg || "") + " expected " + JSON.stringify(b) + ", got " + JSON.stringify(a));
  }
}

/* --- Fixtures --- */

function squadRow(name, team, pos, form, diff, extra) {
  var row = {
    web_name: name,
    team_short: team,
    position: pos,
    cost: 5.0,
    total_points: 40,
    form: form,
    status: "available",
    next_fixture: diff == null ? null : { opponent: "OPP", home: true, difficulty: diff },
  };
  if (extra) Object.keys(extra).forEach(function (k) { row[k] = extra[k]; });
  return row;
}

function scoutRow(name, team, pos, xgi90, ease, extra) {
  var row = {
    name: name, team: team, position: pos, price: 5.0,
    points: 40, form: 5.0, status: "a",
    xgi90: xgi90, ease: ease,
  };
  if (extra) Object.keys(extra).forEach(function (k) { row[k] = extra[k]; });
  return row;
}

/* A 15-man squad from per-position form arrays, all fixtures
 * difficulty 3, no xGI. score = form + 1 for every player. */
function formedSquad(defForms, midForms, fwdForms) {
  var rows = [
    squadRow("GK1", "AAA", "GK", 5, 3),
    squadRow("GK2", "BBB", "GK", 1, 3),
  ];
  defForms.forEach(function (f, i) {
    rows.push(squadRow("DEF" + (i + 1), "AAA", "DEF", f, 3));
  });
  midForms.forEach(function (f, i) {
    rows.push(squadRow("MID" + (i + 1), "BBB", "MID", f, 3));
  });
  fwdForms.forEach(function (f, i) {
    rows.push(squadRow("FWD" + (i + 1), "CCC", "FWD", f, 3));
  });
  return rows;
}

/* The real GW13 squad, fixed difficulties. */
function gw13Squad() {
  return [
    squadRow("Verbruggen", "BHA", "GK", 4.8, 4),
    squadRow("Bentley", "COV", "GK", 0.0, 2),
    squadRow("Calafiori", "ARS", "DEF", 3.2, 3),
    squadRow("Muharemović", "LEE", "DEF", 5.8, 3),
    squadRow("Thomas", "COV", "DEF", 1.0, 3),
    squadRow("Van Hecke", "TOT", "DEF", 6.2, 3),
    squadRow("Vuskovic", "BHA", "DEF", 4.5, 3),
    squadRow("Barnes", "NEW", "MID", 2.8, 3),
    squadRow("Groß", "BHA", "MID", 4.0, 3),
    squadRow("Rogers", "CHE", "MID", 4.5, 3),
    squadRow("Tavernier", "BOU", "MID", 3.5, 3),
    squadRow("Wirtz", "LIV", "MID", 7.2, 3),
    squadRow("Evanilson", "BOU", "FWD", 6.0, 3),
    squadRow("Haaland", "MCI", "FWD", 1.5, 3),
    squadRow("N.Jackson", "AVL", "FWD", 6.0, 3),
  ];
}

function names(rows) {
  return rows.map(function (r) { return r.web_name; });
}

/* --- Scoring --- */

test("xiScore follows the captain-score formula", function () {
  var row = squadRow("Wirtz", "LIV", "MID", 7.2, 2);
  var scored = XI.xiScore(row, { xgi90: 0.46, ease: 3.0 });
  // (7.2 + 1) x (6 - 2) / 3 + 2 x 0.46 = 10.93 + 0.92 = 11.85 -> 11.9
  assertEqual(scored.score, 11.9);
  assertEqual(scored.blank, false);
});

test("blank players score 0 and are flagged", function () {
  var row = squadRow("Calafiori", "ARS", "DEF", 3.2, null);
  var scored = XI.xiScore(row, null);
  assertEqual(scored.score, 0);
  assertEqual(scored.blank, true);
});

test("new signings use the scout 3-week ease, or a neutral fixture", function () {
  var row = squadRow("Barry", "EVE", "FWD", 6.8, null, { isNew: true });
  var withEase = XI.xiScore(row, { xgi90: 0.77, ease: 3.0 });
  assertEqual(withEase.score, 9.3, "ease 3.0 -> difficulty 3.0");
  assertEqual(withEase.difficultySource, "ease");
  var noEase = XI.xiScore(row, null);
  assertEqual(noEase.score, 7.8, "neutral difficulty 3, no xGI");
  assertEqual(noEase.difficultySource, "unknown");
});

test("doubtful players are marked down, injured players score 0", function () {
  var base = squadRow("Rogers", "CHE", "MID", 4.5, 3);
  var avail = XI.xiScore(base, null);
  var doubtful = XI.xiScore(
    squadRow("Rogers", "CHE", "MID", 4.5, 3, { status: "Doubtful — 75% chance of playing" }),
    null
  );
  assert(doubtful.score < avail.score, "doubtful scores less than available");
  assertEqual(doubtful.doubtful, true);
  var injured = XI.xiScore(
    squadRow("Rogers", "CHE", "MID", 4.5, 3, { status: "Injured — hamstring" }),
    null
  );
  assertEqual(injured.score, 0);
  assertEqual(injured.injured, true);
});

/* --- Formation legality: every legal formation can be produced --- */

test("formation 5-4-1 wins when defenders dominate", function () {
  var pick = XI.pickXI(formedSquad([8, 8, 8, 8, 8], [5, 5, 5, 5, 5], [1, 1, 1]), [], null);
  assertEqual(pick.formation, "5-4-1");
  assertEqual(pick.starters.length, 11);
  assertEqual(pick.bench.length, 4);
});

test("formation 3-4-3 wins when forwards dominate", function () {
  var pick = XI.pickXI(formedSquad([1, 1, 1, 1, 1], [5, 5, 5, 5, 5], [8, 8, 8]), [], null);
  assertEqual(pick.formation, "3-4-3");
});

test("formation 3-5-2 wins when midfielders dominate", function () {
  var pick = XI.pickXI(formedSquad([1, 1, 1, 1, 1], [8, 8, 8, 8, 8], [2, 2, 2]), [], null);
  assertEqual(pick.formation, "3-5-2");
});

test("formation 4-5-1 wins with a strong midfield and weak forwards", function () {
  var pick = XI.pickXI(formedSquad([4, 4, 4, 4, 4], [8, 8, 8, 8, 8], [1, 1, 1]), [], null);
  assertEqual(pick.formation, "4-5-1");
});

test("formation 5-3-2 wins with a strong defence and decent forwards", function () {
  var pick = XI.pickXI(formedSquad([8, 8, 8, 8, 8], [3, 3, 3, 3, 3], [4, 4, 4]), [], null);
  assertEqual(pick.formation, "5-3-2");
});

test("formation 4-4-2 wins on a balanced squad with a weak fifth defender", function () {
  var pick = XI.pickXI(formedSquad([8, 8, 8, 8, 1], [6, 6, 6, 6, 6], [7, 7, 1]), [], null);
  assertEqual(pick.formation, "4-4-2");
});

test("formation 4-3-3 wins with a strong front three", function () {
  var pick = XI.pickXI(formedSquad([6, 6, 6, 6, 1], [4, 4, 4, 4, 4], [8, 8, 8]), [], null);
  assertEqual(pick.formation, "4-3-3");
});

test("every formation produced is FPL-legal", function () {
  var seed = 7;
  function rnd() {
    seed = (seed * 1103515245 + 12345) % 2147483648;
    return seed / 2147483648;
  }
  for (var i = 0; i < 40; i++) {
    var defs = [], mids = [], fwds = [];
    for (var d = 0; d < 5; d++) defs.push(Math.round(rnd() * 8 * 10) / 10);
    for (var m = 0; m < 5; m++) mids.push(Math.round(rnd() * 8 * 10) / 10);
    for (var f = 0; f < 3; f++) fwds.push(Math.round(rnd() * 8 * 10) / 10);
    var pick = XI.pickXI(formedSquad(defs, mids, fwds), [], null);
    assert(pick !== null, "pick exists for random squad " + i);
    assertEqual(pick.starters.length, 11, "11 starters");
    assertEqual(pick.bench.length, 4, "4 on the bench");
    assert(XI.isLegalFormation(pick.counts), "formation " + pick.formation + " is legal");
    assertEqual(pick.formation, XI.formationLabel(pick.counts));
  }
});

/* --- GW13 squad --- */

test("GW13 pick is legal, has the captain, and benches the cold players", function () {
  var pick = XI.pickXI(gw13Squad(), [], "Wirtz");
  assert(pick !== null);
  assertEqual(pick.starters.length, 11);
  assertEqual(pick.bench.length, 4);
  assert(XI.isLegalFormation(pick.counts), "formation " + pick.formation + " legal");
  assert(names(pick.starters).indexOf("Wirtz") !== -1, "captain starts");
  assert(names(pick.starters).indexOf("Verbruggen") !== -1, "in-form GK starts");
  assert(names(pick.bench).indexOf("Bentley") !== -1, "out-of-form GK benched");
  assert(names(pick.bench).indexOf("Haaland") !== -1, "cold Haaland (form 1.5) benched");
  assert(names(pick.bench).indexOf("Thomas") !== -1, "cold Thomas (form 1.0) benched");
  // Bench is ordered by expected points, highest first.
  var scores = pick.bench.map(function (r) { return r.xiScore; });
  for (var i = 1; i < scores.length; i++) {
    assert(scores[i] <= scores[i - 1], "bench ordered desc: " + scores.join(","));
  }
});

/* --- Captain --- */

test("a low-scoring captain is forced into the XI", function () {
  var pick = XI.pickXI(gw13Squad(), [], "Thomas");
  assert(names(pick.starters).indexOf("Thomas") !== -1, "captain Thomas starts");
  assertEqual(pick.captainForced, true);
  assert(pick.droppedForCaptain !== null, "someone was dropped for the captain");
  assert(names(pick.bench).indexOf(pick.droppedForCaptain) !== -1, "dropped player is benched");
  assert(XI.isLegalFormation(pick.counts), "formation still legal after forcing the captain");
});

test("a goalkeeper captain swaps the goalkeepers", function () {
  var pick = XI.pickXI(gw13Squad(), [], "Bentley");
  assert(names(pick.starters).indexOf("Bentley") !== -1, "captain Bentley starts in goal");
  assert(names(pick.bench).indexOf("Verbruggen") !== -1, "Verbruggen benched");
  assertEqual(pick.counts.gk, 1);
});

/* --- Injured and blank handling --- */

test("an injured star never starts, even with the best form", function () {
  var rows = gw13Squad().map(function (r) {
    if (r.web_name === "Wirtz") r.status = "Injured — ankle";
    return r;
  });
  var pick = XI.pickXI(rows, [], "Van Hecke");
  assert(names(pick.bench).indexOf("Wirtz") !== -1, "injured Wirtz benched");
  assertEqual(pick.starters.length, 11);
});

test("a blank player scores 0 and is benched when a replacement exists", function () {
  var rows = gw13Squad().map(function (r) {
    if (r.web_name === "Van Hecke") r.next_fixture = null;
    return r;
  });
  var pick = XI.pickXI(rows, [], "Wirtz");
  assert(names(pick.bench).indexOf("Van Hecke") !== -1, "blank Van Hecke benched");
});

/* --- My week transfer integration --- */

test("a transferred-in player becomes eligible, the sold player disappears", function () {
  var data = {
    meta: { next_gameweek: 13 },
    team: {
      rows: gw13Squad(),
      squad_value: 99.1, bank: 3.3, free_transfers: 0,
      chips: { wildcard: "used GW6", free_hit: "used GW4", bench_boost: "available", triple_captain: "available" },
    },
    scout: [
      { name: "Barry", team: "EVE", position: "FWD", price: 5.7, points: 57, form: 6.8, status: "a", ease: 3.0, xgi90: 0.77 },
    ],
    captain: { squad: [{ name: "Wirtz", score: 11.9, reason: "" }], pool: [] },
  };
  var decisions = D.emptyDecisions(13);
  decisions.transfers.push({
    out: "Haaland", outTeam: "MCI",
    in: "Barry", inTeam: "EVE",
    position: "FWD", outPrice: 15.7, inPrice: 5.7,
  });
  var view = D.applyDecisions(data, decisions);
  assertEqual(view.squadRows.length, 15);
  assert(names(view.squadRows).indexOf("Haaland") === -1, "Haaland gone");
  assert(names(view.squadRows).indexOf("Barry") !== -1, "Barry in the squad");
  var pick = XI.pickXI(view.squadRows, data.scout, view.captain.name);
  assert(pick !== null);
  assertEqual(pick.starters.length, 11);
  assert(names(pick.starters).indexOf("Barry") !== -1, "in-form Barry starts");
  assertEqual(view.captain.name, "Wirtz");
  assert(names(pick.starters).indexOf("Wirtz") !== -1, "captain still starts after a transfer");
});

/* --- Overrides --- */

test("a same-position swap applies, and undo restores the recommendation", function () {
  var pick = XI.pickXI(gw13Squad(), [], "Wirtz");
  var out = pick.starters.find(function (r) { return r.web_name === "Vuskovic"; });
  var sub = pick.bench.find(function (r) { return r.position === "DEF"; });
  assert(out && sub, "Vuskovic starts and a DEF is benched");
  var swapped = XI.applyXiOverrides(pick, [
    { out: out.web_name, outTeam: out.team_short, in: sub.web_name, inTeam: sub.team_short },
  ], "Wirtz");
  assertEqual(swapped.applied.length, 1);
  assertEqual(swapped.ignored, 0);
  assert(names(swapped.starters).indexOf(sub.web_name) !== -1, "sub is now a starter");
  assert(names(swapped.bench).indexOf(out.web_name) !== -1, "starter is now benched");
  assert(XI.isLegalFormation(swapped.counts), "formation legal after swap");
  var undone = XI.applyXiOverrides(pick, [], "Wirtz");
  assertEqual(names(undone.starters).sort().join(","), names(pick.starters).sort().join(","));
});

test("a formation-breaking swap is ignored", function () {
  var pick = XI.pickXI(formedSquad([8, 8, 8, 8, 8], [5, 5, 5, 5, 5], [1, 1, 1]), [], null);
  assertEqual(pick.formation, "5-4-1");
  // Dropping the only forward for a midfielder leaves 5-5-0: no
  // forwards, which is not a legal formation.
  var fwdStarter = pick.starters.find(function (r) { return r.position === "FWD"; });
  var midBench = pick.bench.find(function (r) { return r.position === "MID"; });
  var swapped = XI.applyXiOverrides(pick, [
    { out: fwdStarter.web_name, outTeam: fwdStarter.team_short, in: midBench.web_name, inTeam: midBench.team_short },
  ], null);
  assertEqual(swapped.applied.length, 0, "5-4-1 minus its only forward is illegal");
  assertEqual(swapped.ignored, 1);
  assertEqual(swapped.formation, "5-4-1");
});

test("a formation-legal cross-position swap applies", function () {
  var pick = XI.pickXI(gw13Squad(), [], "Wirtz");
  assertEqual(pick.formation, "4-4-2", "GW13 recommends 4-4-2");
  var midStarter = pick.starters
    .filter(function (r) { return r.position === "MID"; })
    .sort(function (a, b) { return a.xiScore - b.xiScore; })[0];
  assert(midStarter.web_name !== "Wirtz", "swapping out a non-captain");
  var defBench = pick.bench.find(function (r) { return r.position === "DEF"; });
  var swapped = XI.applyXiOverrides(pick, [
    { out: midStarter.web_name, outTeam: midStarter.team_short, in: defBench.web_name, inTeam: defBench.team_short },
  ], "Wirtz");
  assertEqual(swapped.applied.length, 1, "4-4-2 -> 5-3-2 is legal");
  assertEqual(swapped.formation, "5-3-2");
});

test("the captain cannot be swapped out, and unknown players are ignored", function () {
  var pick = XI.pickXI(gw13Squad(), [], "Wirtz");
  var benchMid = pick.bench.find(function (r) { return r.position === "MID"; });
  var swapped = XI.applyXiOverrides(pick, [
    { out: "Wirtz", outTeam: "LIV", in: benchMid.web_name, inTeam: benchMid.team_short },
    { out: "Nobody", outTeam: "XXX", in: "Else", inTeam: "YYY" },
  ], "Wirtz");
  assertEqual(swapped.applied.length, 0);
  assertEqual(swapped.ignored, 2);
  assert(names(swapped.starters).indexOf("Wirtz") !== -1, "captain stays");
});

test("eligibleSwaps offers same-position bench players, never for the captain", function () {
  var pick = XI.pickXI(gw13Squad(), [], "Wirtz");
  var starter = pick.starters.find(function (r) { return r.web_name === "Vuskovic"; });
  var options = XI.eligibleSwaps(pick, starter, "Wirtz");
  assert(options.length >= 1, "at least one bench option");
  assert(options.every(function (o) { return o.position === "DEF" || XI.isLegalFormation(XI.countsOf(pick.starters.map(function (r) {
    return r.web_name === starter.web_name ? o : r;
  }))); }), "every option keeps the formation legal");
  var captainRow = pick.starters.find(function (r) { return r.web_name === "Wirtz"; });
  assertEqual(XI.eligibleSwaps(pick, captainRow, "Wirtz").length, 0, "no swaps offered for the captain");
});

test("validateXiSwaps drops malformed entries", function () {
  var good = { out: "A", outTeam: "AAA", in: "B", inTeam: "BBB" };
  var kept = XI.validateXiSwaps([good, { out: "A" }, "nope", null, { out: "A", outTeam: "AAA", in: "B" }]);
  assertEqual(kept.length, 1);
  assertEqual(kept[0].out, "A");
});

console.log("\n" + passes + " passed, " + failures + " failed");
process.exit(failures ? 1 : 0);
