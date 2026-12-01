/* Tests for loading another manager's team (docs/foreign.js).
 * Run: node tests/test_foreign.js — no dependencies.
 * The fetch tests use a fake fetch function returning canned proxy
 * responses; no real network is used. The build tests use a small
 * player pool that mirrors the real GW13 state.
 */
"use strict";

var F = require("../docs/foreign.js");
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

var asyncTests = [];
function asyncTest(name, fn) {
  asyncTests.push([name, fn]);
}

function assert(cond, msg) {
  if (!cond) throw new Error(msg || "assertion failed");
}

function assertEqual(a, b, msg) {
  if (a !== b) throw new Error((msg || "not equal") + ": " + a + " !== " + b);
}

/* ---------- Fake player pool ---------- */

function player(id, name, team, position, price, form, xgi90, minutes, status) {
  return {
    id: id,
    name: name,
    team: team,
    position: position,
    price: price,
    points: 60,
    form: form,
    value: 0.8,
    ease: 3.0,
    xgi90: xgi90,
    ict_per_game: 10,
    score: 30,
    status: status || "a",
    news: status === "d" ? "Ankle injury - 75% chance of playing" : "",
    congested: false,
    blank: false,
    minutes: minutes == null ? 270 : minutes,
    reason: name + " — form " + form.toFixed(1),
    next_fixture: { opponent: "SUN", home: true, difficulty: 2, kickoff: "2026-12-02T19:30:00Z", event: 13 },
  };
}

/* Tehj's 15, in picks order. */
var SQUAD = [
  player(1, "Verbruggen", "BHA", "GK", 4.8, 3.3, 0.0),
  player(2, "Bentley", "COV", "GK", 3.9, 0.0, 0.0),
  player(3, "Calafiori", "ARS", "DEF", 5.9, 3.2, 0.1),
  player(4, "Muharemović", "LEE", "DEF", 5.2, 6.7, 0.15),
  player(5, "Vuskovic", "BHA", "DEF", 5.4, 4.3, 0.1, 270, "d"),
  player(6, "Van Hecke", "TOT", "DEF", 5.3, 8.0, 0.22),
  player(7, "Thomas", "COV", "DEF", 4.0, 1.3, 0.05),
  player(8, "Wirtz", "LIV", "MID", 7.6, 9.0, 0.47),
  player(9, "Groß", "BHA", "MID", 6.4, 5.3, 0.2),
  player(10, "Tavernier", "BOU", "MID", 6.8, 7.0, 0.3),
  player(11, "Rogers", "CHE", "MID", 8.3, 3.0, 0.25),
  player(12, "Barnes", "NEW", "MID", 6.0, 5.0, 0.2),
  player(13, "Haaland", "MCI", "FWD", 15.7, 4.3, 0.6),
  player(14, "N.Jackson", "AVL", "FWD", 7.3, 6.0, 0.52),
  player(15, "Evanilson", "BOU", "FWD", 6.7, 7.3, 0.4),
];

/* Extra pool players, for replacements. */
var POOL = [
  player(16, "Ajer", "BRE", "DEF", 4.5, 7.3, 0.12),
  player(17, "Robertson", "TOT", "DEF", 4.3, 5.5, 0.26),
  player(18, "Justin", "LEE", "DEF", 4.6, 6.3, 0.18),
  player(19, "McBurnie", "HUL", "FWD", 5.5, 9.8, 0.5),
  player(20, "Barry", "EVE", "FWD", 5.7, 6.0, 0.4),
  player(21, "Sels", "NFO", "GK", 5.0, 6.0, 0.0),
  player(22, "Youth", "ARS", "MID", 4.5, 2.0, 0.1, 45),
  player(23, "Crook", "MCI", "FWD", 6.0, 5.0, 0.3, 270, "i"),
];

function fakeData() {
  return {
    meta: {
      generated_at: "2026-11-30T16:00:00+00:00",
      current_gameweek: 12,
      next_gameweek: 13,
      next_deadline: "2026-12-01T18:30:00Z",
      team_source: "live",
      notes: [],
    },
    team: { rows: [], squad_value: 0, bank: 3.3, total_value: 0, free_transfers: 2, chips: {} },
    scout: [],
    captain: { squad: [], pool: [] },
    transfers: [],
    fixtures: { best: [], worst: [], blanks: [], doubles: [] },
    players: SQUAD.concat(POOL),
  };
}

function fakeHistory() {
  var events = [
    [1, 1, 0], [2, 0, 0], [3, 0, 0], [4, 1, 0], [5, 0, 0], [6, 0, 0],
    [7, 0, 0], [8, 0, 0], [9, 4, 0], [10, 0, 0], [11, 0, 0], [12, 3, 0],
  ];
  return {
    current: events.map(function (e) {
      return { event: e[0], event_transfers: e[1], event_transfers_cost: e[2] };
    }),
    chips: [
      { name: "freehit", event: 4 },
      { name: "wildcard", event: 6 },
    ],
  };
}

function fakeEntryData(entryId, pickIds) {
  return {
    picks: {
      picks: pickIds.map(function (id, i) {
        return {
          element: id,
          position: i + 1,
          is_captain: id === 8,
          is_vice_captain: id === 13,
        };
      }),
    },
    entry: { id: entryId, last_deadline_bank: 33 },
    history: fakeHistory(),
  };
}

/* ---------- Entry ID validation ---------- */

test("validateEntryId accepts a plain number", function () {
  var r = F.validateEntryId("522419");
  assert(r.ok, "should be ok");
  assertEqual(r.id, 522419);
});

test("validateEntryId trims whitespace", function () {
  assertEqual(F.validateEntryId(" 522419 ").id, 522419);
});

test("validateEntryId rejects text and blanks", function () {
  assert(!F.validateEntryId("abc").ok, "abc should fail");
  assert(!F.validateEntryId("").ok, "empty should fail");
  assert(!F.validateEntryId("12.5").ok, "decimal should fail");
});

/* ---------- Chips and free transfers ---------- */

test("deriveChips reads used chips from history", function () {
  var chips = F.deriveChips(fakeHistory());
  assertEqual(chips.free_hit, "used GW4");
  assertEqual(chips.wildcard, "used GW6");
  assertEqual(chips.bench_boost, "available");
  assertEqual(chips.triple_captain, "available");
});

test("deriveFreeTransfers rebuilds the banked count", function () {
  assertEqual(F.deriveFreeTransfers(fakeHistory()), 1);
  assertEqual(F.deriveFreeTransfers({ current: [] }), 1);
  var quiet = { current: [1, 2, 3, 4, 5, 6].map(function (gw) {
    return { event: gw, event_transfers: 0, event_transfers_cost: 0 };
  }) };
  assertEqual(F.deriveFreeTransfers(quiet), 4);
});

/* ---------- Building a foreign team ---------- */

test("buildForeignData builds the team from picks", function () {
  var data = fakeData();
  var foreign = F.buildForeignData(
    data,
    fakeEntryData(522419, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15])
  );
  assertEqual(foreign.team.rows.length, 15);
  assertEqual(foreign.team.bank, 3.3);
  assertEqual(foreign.team.free_transfers, 1);
  assertEqual(foreign.team.chips.free_hit, "used GW4");
  assertEqual(foreign.meta.team_source, "entry 522419");
  assertEqual(foreign.team.rows[7].web_name, "Wirtz");
  assert(foreign.team.rows[7].is_captain, "Wirtz should be captain");
  assertEqual(foreign.captain.squad[0].name, "Wirtz");
  assertEqual(foreign.transfers.length, 3);
  assert(foreign.transfers[0].options.length > 0, "top sell should have options");
});

test("buildForeignData ranks the doubt as the top sell", function () {
  var data = fakeData();
  var foreign = F.buildForeignData(
    data,
    fakeEntryData(522419, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15])
  );
  assertEqual(foreign.transfers[0].sell_name, "Vuskovic");
});

test("buildForeignData skips low-minute and injured replacements", function () {
  var data = fakeData();
  var foreign = F.buildForeignData(
    data,
    fakeEntryData(522419, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15])
  );
  var names = [];
  foreign.transfers.forEach(function (t) {
    t.options.forEach(function (o) { names.push(o.name); });
  });
  assert(names.indexOf("Youth") === -1, "45-minute player must not be suggested");
  assert(names.indexOf("Crook") === -1, "injured player must not be suggested");
});

test("buildForeignData works for a different entry", function () {
  var data = fakeData();
  var pickIds = [21, 2, 16, 4, 17, 6, 7, 19, 9, 10, 11, 12, 20, 14, 15];
  var foreign = F.buildForeignData(data, fakeEntryData(987654, pickIds));
  assertEqual(foreign.team.rows.length, 15);
  assertEqual(foreign.meta.team_source, "entry 987654");
  assertEqual(foreign.team.rows[0].web_name, "Sels");
  assertEqual(foreign.captain.squad[0].name, "McBurnie");
});

test("buildForeignData flags unmatched picks", function () {
  var data = fakeData();
  var foreign = F.buildForeignData(
    data,
    fakeEntryData(522419, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 99999])
  );
  assertEqual(foreign.team.rows.length, 14);
  assert(foreign.meta.notes.some(function (n) { return n.indexOf("1 player") !== -1; }), "should note the missing player");
});

/* ---------- Decisions stay separate per entry ---------- */

test("createStore scope keeps foreign decisions separate", function () {
  var backend = D.memoryBackend();
  var mine = D.createStore(backend);
  var theirs = D.createStore(backend, "entry987654");
  assertEqual(D.storageKey(13), "fpl-scout.decisions.v1.gw13");
  assertEqual(D.storageKey(13, "entry987654"), "fpl-scout.decisions.v1.gw13.entry987654");
  var d1 = D.emptyDecisions(13);
  d1.captain = "Wirtz";
  mine.save(d1);
  var d2 = D.emptyDecisions(13);
  d2.captain = "McBurnie";
  theirs.save(d2);
  assertEqual(mine.load(13).captain, "Wirtz");
  assertEqual(theirs.load(13).captain, "McBurnie");
});

/* ---------- Proxy fetch ---------- */

function proxyResponse(inner) {
  return {
    ok: true,
    json: function () {
      return Promise.resolve({ contents: JSON.stringify(inner), status: { url: "https://example.com" } });
    },
  };
}

function fakeFetchFor(entryId) {
  var picks = fakeEntryData(entryId, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]);
  return function (url) {
    var decoded = decodeURIComponent(url);
    if (decoded.indexOf("/picks/") !== -1) {
      return Promise.resolve(proxyResponse(picks.picks));
    }
    if (decoded.indexOf("/history/") !== -1) {
      return Promise.resolve(proxyResponse(picks.history));
    }
    if (decoded.indexOf("/entry/" + entryId + "/") !== -1) {
      return Promise.resolve(proxyResponse(picks.entry));
    }
    return Promise.resolve(proxyResponse({ detail: "Not found." }));
  };
}

asyncTest("fetchEntryData parses the three proxy responses", async function () {
  var data = await F.fetchEntryData(522419, 12, fakeFetchFor(522419));
  assertEqual(data.picks.picks.length, 15);
  assertEqual(data.entry.id, 522419);
  assertEqual(data.entry.last_deadline_bank, 33);
  assertEqual(data.history.chips.length, 2);
});

asyncTest("fetchEntryData rejects an unknown entry", async function () {
  var fetchFn = function () {
    return Promise.resolve(proxyResponse({ detail: "Not found." }));
  };
  var failed = false;
  try {
    await F.fetchEntryData(1, 12, fetchFn);
  } catch (err) {
    failed = true;
    assert(err.message.indexOf("not found") !== -1, "should say not found");
  }
  assert(failed, "should have rejected");
});

asyncTest("fetchEntryData rejects when the proxy is down", async function () {
  var fetchFn = function () {
    return Promise.reject(new Error("network down"));
  };
  var failed = false;
  try {
    await F.fetchEntryData(522419, 12, fetchFn);
  } catch (err) {
    failed = true;
  }
  assert(failed, "should have rejected");
});

/* ---------- Runner ---------- */

(async function () {
  for (var i = 0; i < asyncTests.length; i++) {
    var name = asyncTests[i][0];
    var fn = asyncTests[i][1];
    try {
      await fn();
      passes += 1;
      console.log("ok - " + name);
    } catch (err) {
      failures += 1;
      console.log("FAIL - " + name + ": " + err.message);
    }
  }
  console.log("\n" + passes + " passed, " + failures + " failed");
  process.exit(failures ? 1 : 0);
})();
