/* Tests for the My week decision rules (docs/decisions.js).
 * Run: node tests/test_decisions.js — no dependencies.
 * Mirrors the real GW13 starting state: bank £3.3m, 0 free
 * transfers, wildcard used GW6, free hit used GW4, bench boost
 * and triple captain available.
 */
"use strict";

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

function assertDeepEqual(a, b, msg) {
  assertEqual(JSON.stringify(a), JSON.stringify(b), msg);
}

/* --- Fixtures: the real GW13 squad (live prices) --- */
function baseData(overrides) {
  var rows = [
    { web_name: "Verbruggen", team_short: "BHA", position: "GK", cost: 4.8, total_points: 59, form: 4.8, status: "available", next_fixture: { opponent: "BOU", home: false, difficulty: 4 } },
    { web_name: "Bentley", team_short: "COV", position: "GK", cost: 3.9, total_points: 0, form: 0.0, status: "available", next_fixture: { opponent: "IPS", home: true, difficulty: 2 } },
    { web_name: "Calafiori", team_short: "ARS", position: "DEF", cost: 5.9, total_points: 40, form: 3.2, status: "available", next_fixture: null },
    { web_name: "Muharemović", team_short: "LEE", position: "DEF", cost: 5.2, total_points: 30, form: 5.8, status: "available", next_fixture: null },
    { web_name: "Thomas", team_short: "COV", position: "DEF", cost: 4.0, total_points: 12, form: 1.0, status: "available", next_fixture: null },
    { web_name: "Van Hecke", team_short: "TOT", position: "DEF", cost: 5.2, total_points: 45, form: 6.2, status: "available", next_fixture: null },
    { web_name: "Vuskovic", team_short: "BHA", position: "DEF", cost: 5.4, total_points: 38, form: 4.5, status: "available", next_fixture: null },
    { web_name: "Barnes", team_short: "NEW", position: "MID", cost: 6.0, total_points: 28, form: 2.8, status: "available", next_fixture: null },
    { web_name: "Groß", team_short: "BHA", position: "MID", cost: 6.4, total_points: 55, form: 4.0, status: "available", next_fixture: null },
    { web_name: "Rogers", team_short: "CHE", position: "MID", cost: 8.3, total_points: 60, form: 4.5, status: "available", next_fixture: null },
    { web_name: "Tavernier", team_short: "BOU", position: "MID", cost: 6.8, total_points: 42, form: 3.5, status: "available", next_fixture: null },
    { web_name: "Wirtz", team_short: "LIV", position: "MID", cost: 7.6, total_points: 48, form: 7.2, status: "available", next_fixture: null },
    { web_name: "Evanilson", team_short: "BOU", position: "FWD", cost: 6.6, total_points: 44, form: 6.0, status: "available", next_fixture: null },
    { web_name: "Haaland", team_short: "MCI", position: "FWD", cost: 15.7, total_points: 70, form: 1.5, status: "available", next_fixture: null },
    { web_name: "N.Jackson", team_short: "AVL", position: "FWD", cost: 7.3, total_points: 35, form: 6.0, status: "available", next_fixture: null },
  ];
  var data = {
    meta: { next_gameweek: 13 },
    team: {
      rows: rows,
      squad_value: 99.1,
      bank: 3.3,
      free_transfers: 0,
      chips: {
        wildcard: "used GW6",
        free_hit: "used GW4",
        bench_boost: "available",
        triple_captain: "available",
      },
    },
    scout: [
      { name: "Barry", team: "EVE", position: "FWD", price: 5.7, points: 57, form: 6.8, status: "a" },
      { name: "Tzolakis", team: "HUL", position: "GK", price: 4.7, points: 40, form: 4.2, status: "a" },
      { name: "Ajer", team: "BRE", position: "DEF", price: 4.5, points: 33, form: 7.5, status: "a" },
      { name: "Van Hecke", team: "TOT", position: "DEF", price: 5.2, points: 45, form: 6.2, status: "a" },
      { name: "Mitoma", team: "BHA", position: "MID", price: 6.5, points: 50, form: 5.5, status: "a" },
      { name: "Injured One", team: "LEE", position: "MID", price: 5.0, points: 20, form: 2.0, status: "i" },
    ],
    captain: {
      squad: [
        { name: "Wirtz", score: 11.9, reason: "Wirtz — form 7.2 vs SUN (home)" },
        { name: "Van Hecke", score: 10.1, reason: "Van Hecke — form 6.2 vs FUL (home)" },
        { name: "Rogers", score: 8.2, reason: "Rogers — form 4.5 vs CRY (home)" },
      ],
      pool: [],
    },
  };
  if (overrides) {
    if (overrides.free_transfers !== undefined) data.team.free_transfers = overrides.free_transfers;
    if (overrides.bank !== undefined) data.team.bank = overrides.bank;
  }
  return data;
}

function row(data, name) {
  return data.team.rows.find(function (r) { return r.web_name === name; });
}

function transfer(out, inPlayer) {
  return {
    out: out.web_name, outTeam: out.team_short,
    in: inPlayer.name, inTeam: inPlayer.team,
    position: out.position, outPrice: out.cost, inPrice: inPlayer.price,
  };
}

/* --- Empty week --- */

test("empty week: no cost, bank and captain unchanged", function () {
  var data = baseData();
  var view = D.applyDecisions(data, D.emptyDecisions(13));
  assertEqual(view.pointsCost, 0);
  assertEqual(view.bank, 3.3);
  assertEqual(view.freeTransfersEnd, 0);
  assertEqual(view.squadRows.length, 15);
  assertEqual(view.captain.name, "Wirtz");
  assertEqual(view.captain.score, 11.9);
  assertEqual(view.captainIsOverride, false);
});

/* --- Transfer points cost --- */

test("first transfer costs 4 with 0 free transfers", function () {
  var data = baseData();
  var d = D.emptyDecisions(13);
  d.transfers.push(transfer(row(data, "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 }));
  assertEqual(D.pointsCost(data.team, d), 4);
  assertEqual(D.nextTransferCost(data.team, d), 4);
});

test("one free transfer: first free, second costs 4, third costs 8", function () {
  var data = baseData({ free_transfers: 1 });
  var d = D.emptyDecisions(13);
  assertEqual(D.nextTransferCost(data.team, d), 0);
  d.transfers.push(transfer(row(data, "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 }));
  assertEqual(D.pointsCost(data.team, d), 0);
  assertEqual(D.nextTransferCost(data.team, d), 4);
  d.transfers.push(transfer(row(data, "Bentley"), { name: "Tzolakis", team: "HUL", position: "GK", price: 4.7 }));
  assertEqual(D.pointsCost(data.team, d), 4);
  d.transfers.push(transfer(row(data, "Thomas"), { name: "Ajer", team: "BRE", position: "DEF", price: 4.5 }));
  assertEqual(D.pointsCost(data.team, d), 8);
});

test("free transfers are spent then stop at zero", function () {
  var data = baseData({ free_transfers: 2 });
  var d = D.emptyDecisions(13);
  d.transfers.push(transfer(row(data, "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 }));
  d.transfers.push(transfer(row(data, "Bentley"), { name: "Tzolakis", team: "HUL", position: "GK", price: 4.7 }));
  var view = D.applyDecisions(data, d);
  assertEqual(view.freeTransfersEnd, 0);
  assertEqual(view.pointsCost, 0);
});

/* --- Rolling --- */

test("rolling banks one transfer, capped at five", function () {
  assertEqual(D.freeTransfersEnd(baseData({ free_transfers: 0 }).team, { rolled: true, transfers: [], chipsUsed: [] }), 1);
  assertEqual(D.freeTransfersEnd(baseData({ free_transfers: 4 }).team, { rolled: true, transfers: [], chipsUsed: [] }), 5);
  assertEqual(D.freeTransfersEnd(baseData({ free_transfers: 5 }).team, { rolled: true, transfers: [], chipsUsed: [] }), 5);
});

test("rolling is dropped when a transfer is recorded", function () {
  var d = D.emptyDecisions(13);
  d.rolled = true;
  d.transfers.push(transfer(row(baseData(), "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 }));
  var clean = D.validateDecisions(d, 13);
  assertEqual(clean.rolled, false);
  assertEqual(clean.transfers.length, 1);
});

/* --- Chips --- */

test("wildcard and free hit make transfers free and preserve banked transfers", function () {
  var data = baseData({ free_transfers: 2 });
  ["wildcard", "free_hit"].forEach(function (chip) {
    var d = D.emptyDecisions(13);
    d.chipsUsed = [chip];
    d.transfers.push(transfer(row(data, "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 }));
    d.transfers.push(transfer(row(data, "Bentley"), { name: "Tzolakis", team: "HUL", position: "GK", price: 4.7 }));
    assertEqual(D.pointsCost(data.team, d), 0, chip);
    assertEqual(D.freeTransfersEnd(data.team, d), 2, chip);
    assertEqual(D.transfersAreFree(d), true, chip);
  });
});

test("chips used in earlier weeks cannot be used again", function () {
  var data = baseData();
  var d = D.emptyDecisions(13);
  assertEqual(D.canUseChip(data.team.chips, d, "wildcard").ok, false);
  assertEqual(D.canUseChip(data.team.chips, d, "free_hit").ok, false);
  assertEqual(D.canUseChip(data.team.chips, d, "bench_boost").ok, true);
  assertEqual(D.canUseChip(data.team.chips, d, "triple_captain").ok, true);
});

test("only one chip per week", function () {
  var data = baseData();
  var d = D.emptyDecisions(13);
  d.chipsUsed = ["bench_boost"];
  var check = D.canUseChip(data.team.chips, d, "triple_captain");
  assertEqual(check.ok, false);
  assert(check.reason.indexOf("Only one chip") !== -1, "reason names the rule");
});

test("chip state labels used-earlier, used-this-week and available", function () {
  var data = baseData();
  var d = D.emptyDecisions(13);
  assertEqual(D.chipState(data.team.chips, d, "wildcard").state, "used-earlier");
  assertEqual(D.chipState(data.team.chips, d, "wildcard").note, "used GW6");
  assertEqual(D.chipState(data.team.chips, d, "bench_boost").state, "available");
  d.chipsUsed = ["bench_boost"];
  assertEqual(D.chipState(data.team.chips, d, "bench_boost").state, "used-this-week");
});

/* --- Transfer validation --- */

test("legal swap passes", function () {
  var data = baseData();
  var view = D.applyDecisions(data, D.emptyDecisions(13));
  var res = D.validateTransfer(view.squadRows, view.bank, row(data, "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7, status: "a" });
  assertEqual(res.ok, true, res.reasons.join("; "));
});

test("wrong position is rejected", function () {
  var data = baseData();
  var view = D.applyDecisions(data, D.emptyDecisions(13));
  var res = D.validateTransfer(view.squadRows, view.bank, row(data, "Haaland"), { name: "Tzolakis", team: "HUL", position: "GK", price: 4.7, status: "a" });
  assertEqual(res.ok, false);
  assert(res.reasons.some(function (r) { return r.indexOf("same position") !== -1; }));
});

test("already-owned player is rejected", function () {
  var data = baseData();
  var view = D.applyDecisions(data, D.emptyDecisions(13));
  var res = D.validateTransfer(view.squadRows, view.bank, row(data, "Thomas"), { name: "Van Hecke", team: "TOT", position: "DEF", price: 5.2, status: "a" });
  assertEqual(res.ok, false);
  assert(res.reasons.some(function (r) { return r.indexOf("already in the squad") !== -1; }));
});

test("over-budget transfer is rejected with the maths shown", function () {
  var data = baseData();
  var view = D.applyDecisions(data, D.emptyDecisions(13));
  // Bentley £3.9m + bank £3.3m = £7.2m; a £8.0m keeper is too much.
  var res = D.validateTransfer(view.squadRows, view.bank, row(data, "Bentley"), { name: "Expensive", team: "SUN", position: "GK", price: 8.0, status: "a" });
  assertEqual(res.ok, false);
  assert(res.reasons.some(function (r) { return r.indexOf("£8.0m") !== -1 && r.indexOf("£7.2m") !== -1; }));
});

test("fourth player from one club is rejected; same-club swap is fine", function () {
  var data = baseData();
  var view = D.applyDecisions(data, D.emptyDecisions(13));
  // Brighton already has 3 (Verbruggen, Vuskovic, Groß). Selling
  // Thomas (COV) for Mitoma (BHA) would make 4.
  var res = D.validateTransfer(view.squadRows, view.bank, row(data, "Thomas"), { name: "Mitoma", team: "BHA", position: "MID", price: 6.5, status: "a" });
  assertEqual(res.ok, false);
  assert(res.reasons.some(function (r) { return r.indexOf("4 players") !== -1; }));
  // Selling Groß (BHA) for Mitoma (BHA) keeps Brighton at 3.
  var res2 = D.validateTransfer(view.squadRows, view.bank, row(data, "Groß"), { name: "Mitoma", team: "BHA", position: "MID", price: 6.5, status: "a" });
  assertEqual(res2.ok, true, res2.reasons.join("; "));
});

test("injured incoming player is rejected; unknown status is allowed", function () {
  var data = baseData();
  var view = D.applyDecisions(data, D.emptyDecisions(13));
  var res = D.validateTransfer(view.squadRows, view.bank, row(data, "Barnes"), { name: "Injured One", team: "LEE", position: "MID", price: 5.0, status: "i" });
  assertEqual(res.ok, false);
  var res2 = D.validateTransfer(view.squadRows, view.bank, row(data, "Barnes"), { name: "Unknown", team: "LEE", position: "MID", price: 5.0, status: null });
  assertEqual(res2.ok, true, res2.reasons.join("; "));
});

/* --- Derived view: bank, squad, captain --- */

test("bank and squad value recompute after a transfer", function () {
  var data = baseData();
  var d = D.emptyDecisions(13);
  d.transfers.push(transfer(row(data, "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 }));
  var view = D.applyDecisions(data, d);
  assertEqual(view.bank, 13.3); // 3.3 + 15.7 - 5.7
  assertEqual(view.squadValue, 89.1); // 99.1 - 15.7 + 5.7
  assertEqual(view.totalValue, 102.4);
  assertEqual(view.squadRows.length, 15);
  assert(view.squadRows.some(function (r) { return r.web_name === "Barry" && r.isNew; }), "Barry is in, flagged new");
  assert(!view.squadRows.some(function (r) { return r.web_name === "Haaland"; }), "Haaland is out");
  assertEqual(view.removedRows.length, 1);
  assertEqual(view.removedRows[0].web_name, "Haaland");
});

test("sequential transfers use the running bank", function () {
  var data = baseData();
  var d = D.emptyDecisions(13);
  d.transfers.push(transfer(row(data, "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 }));
  var view = D.applyDecisions(data, d);
  // Bank is now £13.3m, so selling Bentley (£3.9m) for a £10.0m keeper is legal.
  var res = D.validateTransfer(view.squadRows, view.bank, row(data, "Bentley"), { name: "Pricey", team: "SUN", position: "GK", price: 10.0, status: "a" });
  assertEqual(res.ok, true, res.reasons.join("; "));
});

test("captain override replaces the pick; triple captain doubles the score", function () {
  var data = baseData();
  var d = D.emptyDecisions(13);
  d.captain = "Rogers";
  var view = D.applyDecisions(data, d);
  assertEqual(view.captain.name, "Rogers");
  assertEqual(view.captain.score, 8.2);
  assertEqual(view.captainIsOverride, true);
  assert(!view.captainAlts.some(function (c) { return c.name === "Rogers"; }), "override is not also an alternate");
  assertEqual(view.captainAlts[0].name, "Wirtz");
  d.chipsUsed = ["triple_captain"];
  view = D.applyDecisions(data, d);
  assertEqual(view.captain.score, 16.4);
  assertEqual(view.captainTripled, true);
});

test("captain override to a new signing has no score yet", function () {
  var data = baseData();
  var d = D.emptyDecisions(13);
  d.transfers.push(transfer(row(data, "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 }));
  d.captain = "Barry";
  var view = D.applyDecisions(data, d);
  assertEqual(view.captain.name, "Barry");
  assertEqual(view.captain.score, null);
  assertEqual(view.captainIsOverride, true);
});

test("selling the captain pick falls back to the next pick", function () {
  var data = baseData();
  var d = D.emptyDecisions(13);
  d.transfers.push(transfer(row(data, "Wirtz"), { name: "Mitoma", team: "BHA", position: "MID", price: 6.5 }));
  var view = D.applyDecisions(data, d);
  assertEqual(view.captain.name, "Van Hecke");
  assertEqual(view.captain.score, 10.1);
  assertEqual(view.captainIsOverride, false);
});

/* --- Validation of loaded state --- */

test("validateDecisions rejects wrong version, wrong gameweek and bad entries", function () {
  assertDeepEqual(D.validateDecisions({ version: 99, gameweek: 13 }, 13), D.emptyDecisions(13));
  assertDeepEqual(D.validateDecisions(D.emptyDecisions(12), 13), D.emptyDecisions(13));
  assertDeepEqual(D.validateDecisions(null, 13), D.emptyDecisions(13));
  var d = D.validateDecisions({
    version: 1, gameweek: 13,
    transfers: [{ out: "Haaland" }, transfer(row(baseData(), "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 })],
    rolled: false, chipsUsed: ["bench_boost", "triple_captain", "bogus"], captain: "Wirtz",
  }, 13);
  assertEqual(d.transfers.length, 1, "bad transfer dropped");
  assertEqual(d.chipsUsed.length, 1, "only one chip kept, bogus dropped");
  assertEqual(d.captain, "Wirtz");
});

/* --- Storage round-trip --- */

test("storage round-trips, ignores corrupt data and other gameweeks", function () {
  var store = D.createStore(D.memoryBackend());
  var d = D.emptyDecisions(13);
  d.transfers.push(transfer(row(baseData(), "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 }));
  d.chipsUsed = ["bench_boost"];
  d.captain = "Rogers";
  assertEqual(store.save(d), true);
  var loaded = store.load(13);
  assertDeepEqual(loaded, d);
  assertDeepEqual(store.load(14), D.emptyDecisions(14), "other gameweek starts empty");
  store.clear(13);
  assertDeepEqual(store.load(13), D.emptyDecisions(13));
  // Corrupt JSON in the backend is treated as an empty week.
  var backend = D.memoryBackend();
  var store2 = D.createStore(backend);
  backend.setItem(D.storageKey(13), "{not json");
  assertDeepEqual(store2.load(13), D.emptyDecisions(13));
  backend.setItem(D.storageKey(13), JSON.stringify({ version: 2, gameweek: 13 }));
  assertDeepEqual(store2.load(13), D.emptyDecisions(13));
});

test("xi swaps validate and round-trip with the rest of the week", function () {
  var d = D.emptyDecisions(13);
  assertDeepEqual(d.xi, []);
  d.xi.push({ out: "Thomas", outTeam: "COV", in: "Van Hecke", inTeam: "TOT" });
  var store = D.createStore(D.memoryBackend());
  assertEqual(store.save(d), true);
  var loaded = store.load(13);
  assertDeepEqual(loaded.xi, [{ out: "Thomas", outTeam: "COV", in: "Van Hecke", inTeam: "TOT" }]);
  // Malformed swaps are dropped, well-formed ones kept.
  var validated = D.validateDecisions({
    version: 1, gameweek: 13,
    xi: [
      { out: "Thomas", outTeam: "COV", in: "Van Hecke", inTeam: "TOT" },
      { out: "Thomas" },
      "nope",
      null,
    ],
  }, 13);
  assertEqual(validated.xi.length, 1);
  assertEqual(validated.xi[0].in, "Van Hecke");
  // Weeks saved before xi existed still load (xi defaults to []).
  var old = D.validateDecisions({ version: 1, gameweek: 13, transfers: [] }, 13);
  assertDeepEqual(old.xi, []);
});

test("serialise produces the documented JSON shape for the future repo file", function () {
  var d = D.emptyDecisions(13);
  d.transfers.push(transfer(row(baseData(), "Haaland"), { name: "Barry", team: "EVE", position: "FWD", price: 5.7 }));
  var parsed = JSON.parse(D.createStore(D.memoryBackend()).serialise(d));
  assertDeepEqual(Object.keys(parsed).sort(), ["captain", "chipsUsed", "gameweek", "rolled", "transfers", "version", "xi"]);
  assertEqual(parsed.version, 1);
  assertEqual(parsed.gameweek, 13);
  assertEqual(parsed.transfers[0].out, "Haaland");
});

console.log("\n" + passes + " passed, " + failures + " failed");
process.exit(failures ? 1 : 0);
