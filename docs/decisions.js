/* My week — decision rules and storage for the FPL Scout dashboard.
 *
 * All of one gameweek's decisions live in a single versioned JSON
 * object (see emptyDecisions). The same shape maps 1:1 onto a future
 * docs/decisions.json in the repo, so syncing later means swapping
 * the storage backend, not rewriting the rules. Starting XI swaps
 * live in the same object (the `xi` field), so one save covers the
 * whole week.
 *
 * Prices are live prices from the FPL API, the same convention as
 * the transfer suggestions: FPL selling prices can differ slightly
 * from live prices when a player has risen since purchase.
 *
 * Works in the browser (window.FplDecisions) and under node
 * (module.exports) so the same code is tested and shipped.
 */
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.FplDecisions = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var VERSION = 1;
  var MAX_BANKED_TRANSFERS = 4; /* Empirical cap — see README "Notes and limits". */
  var POINTS_PER_EXTRA_TRANSFER = 4;
  var CHIPS = ["wildcard", "free_hit", "bench_boost", "triple_captain"];
  var CHIP_LABELS = {
    wildcard: "Wildcard",
    free_hit: "Free Hit",
    bench_boost: "Bench Boost",
    triple_captain: "Triple Captain",
  };
  var MAX_PER_CLUB = 3;

  function round1(x) {
    return Math.round(x * 10) / 10;
  }

  function clone(obj) {
    return JSON.parse(JSON.stringify(obj));
  }

  /* ---------- State shape ---------- */

  function emptyDecisions(gameweek) {
    return {
      version: VERSION,
      gameweek: gameweek,
      transfers: [], // {out, outTeam, in, inTeam, position, outPrice, inPrice}
      rolled: false,
      chipsUsed: [], // this week's chips, subset of CHIPS
      captain: null, // web_name override, or null for the scout's pick
      xi: [], // Starting XI swaps: {out, outTeam, in, inTeam}
    };
  }

  function isWellFormedTransfer(t) {
    return (
      t &&
      typeof t.out === "string" &&
      typeof t.in === "string" &&
      typeof t.outTeam === "string" &&
      typeof t.inTeam === "string" &&
      typeof t.position === "string" &&
      typeof t.outPrice === "number" &&
      typeof t.inPrice === "number"
    );
  }

  function isWellFormedXiSwap(t) {
    return (
      t &&
      typeof t.out === "string" && t.out &&
      typeof t.outTeam === "string" && t.outTeam &&
      typeof t.in === "string" && t.in &&
      typeof t.inTeam === "string" && t.inTeam
    );
  }

  /* Validate a loaded decisions object. Anything off-spec is dropped
   * back to an empty week rather than trusted. */
  function validateDecisions(raw, gameweek) {
    var d = emptyDecisions(gameweek);
    if (!raw || typeof raw !== "object" || raw.version !== VERSION) return d;
    if (raw.gameweek !== gameweek) return d;
    if (Array.isArray(raw.transfers)) {
      d.transfers = raw.transfers.filter(isWellFormedTransfer).map(clone);
    }
    d.rolled = raw.rolled === true && d.transfers.length === 0;
    if (Array.isArray(raw.chipsUsed)) {
      d.chipsUsed = raw.chipsUsed.filter(function (c) {
        return CHIPS.indexOf(c) !== -1;
      });
      // One chip per gameweek in FPL.
      d.chipsUsed = d.chipsUsed.slice(0, 1);
    }
    if (typeof raw.captain === "string" && raw.captain) {
      d.captain = raw.captain;
    }
    if (Array.isArray(raw.xi)) {
      d.xi = raw.xi.filter(isWellFormedXiSwap).map(clone);
    }
    return d;
  }

  /* ---------- Chips ---------- */

  /* Chips already used in earlier weeks, from the dashboard data
   * (data.team.chips: "available" or "used GW6"). */
  function chipsUsedEarlier(baseChips) {
    var used = {};
    CHIPS.forEach(function (chip) {
      if (baseChips && baseChips[chip] && baseChips[chip] !== "available") {
        used[chip] = baseChips[chip];
      }
    });
    return used;
  }

  function chipState(baseChips, decisions, chip) {
    var earlier = chipsUsedEarlier(baseChips);
    if (earlier[chip]) return { state: "used-earlier", note: earlier[chip] };
    if (decisions.chipsUsed.indexOf(chip) !== -1) {
      return { state: "used-this-week", note: "Used GW" + decisions.gameweek };
    }
    return { state: "available", note: "" };
  }

  function canUseChip(baseChips, decisions, chip) {
    if (CHIPS.indexOf(chip) === -1) {
      return { ok: false, reason: "Unknown chip." };
    }
    if (chipState(baseChips, decisions, chip).state !== "available") {
      return { ok: false, reason: CHIP_LABELS[chip] + " is already used." };
    }
    if (decisions.chipsUsed.length > 0) {
      return {
        ok: false,
        reason:
          "Only one chip per gameweek — " +
          CHIP_LABELS[decisions.chipsUsed[0]] +
          " is already used this week.",
      };
    }
    return { ok: true, reason: "" };
  }

  function transfersAreFree(decisions) {
    return (
      decisions.chipsUsed.indexOf("wildcard") !== -1 ||
      decisions.chipsUsed.indexOf("free_hit") !== -1
    );
  }

  /* ---------- Transfers ---------- */

  /* Squad rows are the dashboard's team rows
   * ({web_name, team_short, position, cost, ...}). */
  function clubCounts(rows) {
    var counts = {};
    rows.forEach(function (r) {
      counts[r.team_short] = (counts[r.team_short] || 0) + 1;
    });
    return counts;
  }

  /* Check one swap against the FPL rules, given the running bank and
   * the squad as it stands after earlier decisions this week.
   * inPlayer: {name, team, position, price, status} — status is the
   * scout letter code ("a"/"d"/"i") when known, null when unknown. */
  function validateTransfer(rows, bank, outRow, inPlayer) {
    var reasons = [];
    if (!outRow) reasons.push("Pick a player to sell first.");
    if (!inPlayer) reasons.push("Pick a player to buy first.");
    if (reasons.length) return { ok: false, reasons: reasons };
    if (outRow.position !== inPlayer.position) {
      reasons.push(
        inPlayer.name +
          " is a " +
          inPlayer.position +
          " — replacements must be the same position as " +
          outRow.web_name +
          " (" +
          outRow.position +
          ")."
      );
    }
    var owned = rows.some(function (r) {
      return r.web_name === inPlayer.name && r.team_short === inPlayer.team;
    });
    if (owned) reasons.push(inPlayer.name + " is already in the squad.");
    if (inPlayer.price > outRow.cost + bank + 1e-9) {
      reasons.push(
        inPlayer.name +
          " costs £" +
          inPlayer.price.toFixed(1) +
          "m, only £" +
          round1(outRow.cost + bank).toFixed(1) +
          "m available (" +
          outRow.web_name +
          " £" +
          outRow.cost.toFixed(1) +
          "m + bank £" +
          bank.toFixed(1) +
          "m)."
      );
    }
    var counts = clubCounts(rows);
    if (inPlayer.team !== outRow.team_short) {
      if ((counts[inPlayer.team] || 0) >= MAX_PER_CLUB) {
        reasons.push(
          "That would be 4 players from " +
            inPlayer.team +
            " (max 3 per club)."
        );
      }
    }
    if (inPlayer.status === "i") {
      reasons.push(inPlayer.name + " is injured.");
    }
    return { ok: reasons.length === 0, reasons: reasons };
  }

  function pointsCost(base, decisions) {
    if (transfersAreFree(decisions)) return 0;
    var free = base.free_transfers || 0;
    var paid = Math.max(0, decisions.transfers.length - free);
    return paid * POINTS_PER_EXTRA_TRANSFER;
  }

  /* Cost of the NEXT transfer, before it is added. */
  function nextTransferCost(base, decisions) {
    if (transfersAreFree(decisions)) return 0;
    var free = base.free_transfers || 0;
    return decisions.transfers.length < free ? 0 : POINTS_PER_EXTRA_TRANSFER;
  }

  function freeTransfersEnd(base, decisions) {
    var start = base.free_transfers || 0;
    if (transfersAreFree(decisions)) return start;
    if (decisions.rolled) return Math.min(MAX_BANKED_TRANSFERS, start + 1);
    return Math.max(0, start - decisions.transfers.length);
  }

  /* ---------- Derived view ---------- */

  /* Apply one week of decisions to the dashboard data and return
   * everything the page renders from. `data` is docs/data.json.
   * base = {free_transfers, bank, chips}; rows = data.team.rows;
   * captainSquad = data.captain.squad; scout = data.scout. */
  function applyDecisions(data, decisions) {
    var base = data.team;
    var d = validateDecisions(decisions, data.meta.next_gameweek);
    var ignored = (decisions && Array.isArray(decisions.transfers)
      ? decisions.transfers.length
      : 0) - d.transfers.length;

    var rows = base.rows.map(clone);
    var removed = [];
    var bank = base.bank;
    d.transfers.forEach(function (t) {
      var idx = rows.findIndex(function (r) {
        return r.web_name === t.out && r.team_short === t.outTeam;
      });
      if (idx === -1) {
        ignored += 1;
        return;
      }
      removed.push(rows[idx]);
      rows.splice(idx, 1);
      bank = round1(bank + t.outPrice - t.inPrice);
      var scoutRow = (data.scout || []).find(function (s) {
        return s.name === t.in && s.team === t.inTeam;
      });
      rows.push({
        web_name: t.in,
        team_short: t.inTeam,
        position: t.position,
        cost: t.inPrice,
        total_points: scoutRow ? scoutRow.points : null,
        form: scoutRow ? scoutRow.form : null,
        status: scoutRow
          ? { a: "available", d: "doubtful", i: "injured" }[scoutRow.status] ||
            "available"
          : "available",
        next_fixture: null,
        isNew: true,
      });
    });

    var squadValue = round1(
      rows.reduce(function (sum, r) {
        return sum + (r.cost || 0);
      }, 0)
    );

    // Captain: override if it is still in the squad, else the
    // scout's top pick that is still in the squad.
    var inSquad = function (name) {
      return rows.some(function (r) {
        return r.web_name === name;
      });
    };
    var captainList = (data.captain.squad || []).filter(function (c) {
      return inSquad(c.name);
    });
    var captain = null;
    var isOverride = false;
    if (d.captain && inSquad(d.captain)) {
      var known = captainList.find(function (c) {
        return c.name === d.captain;
      });
      captain = {
        name: d.captain,
        score: known ? known.score : null,
        reason: known
          ? known.reason
          : "Your pick — no captain score calculated for new signings yet.",
      };
      isOverride = true;
    } else if (captainList.length) {
      captain = clone(captainList[0]);
    }
    var tripled = d.chipsUsed.indexOf("triple_captain") !== -1;
    if (captain && captain.score != null && tripled) {
      captain.score = round1(captain.score * 2);
    }

    var chips = {};
    CHIPS.forEach(function (chip) {
      chips[chip] = chipState(base.chips, d, chip);
    });

    return {
      gameweek: d.gameweek,
      decisions: d,
      ignored: ignored,
      squadRows: rows,
      removedRows: removed,
      bank: bank,
      bankStart: base.bank,
      squadValue: squadValue,
      totalValue: round1(squadValue + bank),
      freeTransfersStart: base.free_transfers || 0,
      freeTransfersEnd: freeTransfersEnd(base, d),
      pointsCost: pointsCost(base, d),
      transfersFree: transfersAreFree(d),
      rolled: d.rolled,
      captain: captain,
      captainIsOverride: isOverride,
      captainTripled: tripled,
      captainAlts: captainList.filter(function (c) {
        return !captain || c.name !== captain.name;
      }),
      chips: chips,
    };
  }

  /* ---------- Storage ---------- */

  /* A scope namespaces one manager's decisions: the default view
   * uses no scope, so existing saved decisions keep their keys. A
   * foreign team loaded by entry ID uses scope "entry<id>", so one
   * visitor's decisions never touch another manager's. */
  function storageKey(gameweek, scope) {
    return (
      "fpl-scout.decisions.v1.gw" +
      gameweek +
      (scope ? "." + scope : "")
    );
  }

  /* A storage backend is {getItem(k), setItem(k, v), removeItem(k)}.
   * localStorage in the browser; an in-memory map under node/tests. */
  function memoryBackend() {
    var map = {};
    return {
      getItem: function (k) {
        return Object.prototype.hasOwnProperty.call(map, k) ? map[k] : null;
      },
      setItem: function (k, v) {
        map[k] = String(v);
      },
      removeItem: function (k) {
        delete map[k];
      },
    };
  }

  function defaultBackend() {
    try {
      if (typeof localStorage !== "undefined" && localStorage) {
        return localStorage;
      }
    } catch (e) {
      /* storage unavailable (private mode, blocked) — fall through */
    }
    return memoryBackend();
  }

  function createStore(backend, scope) {
    var store = backend || defaultBackend();
    return {
      load: function (gameweek) {
        var raw = null;
        try {
          raw = store.getItem(storageKey(gameweek, scope));
        } catch (e) {
          raw = null;
        }
        if (!raw) return emptyDecisions(gameweek);
        try {
          return validateDecisions(JSON.parse(raw), gameweek);
        } catch (e) {
          return emptyDecisions(gameweek);
        }
      },
      save: function (decisions) {
        try {
          store.setItem(
            storageKey(decisions.gameweek, scope),
            JSON.stringify(decisions)
          );
          return true;
        } catch (e) {
          return false;
        }
      },
      clear: function (gameweek) {
        try {
          store.removeItem(storageKey(gameweek, scope));
        } catch (e) {
          /* ignore */
        }
      },
      /* Serialise for the future repo-file sync (phase 2): the same
       * JSON shape, so docs/decisions.json is this object verbatim. */
      serialise: function (decisions) {
        return JSON.stringify(decisions, null, 2);
      },
    };
  }

  return {
    VERSION: VERSION,
    CHIPS: CHIPS,
    CHIP_LABELS: CHIP_LABELS,
    MAX_BANKED_TRANSFERS: MAX_BANKED_TRANSFERS,
    POINTS_PER_EXTRA_TRANSFER: POINTS_PER_EXTRA_TRANSFER,
    emptyDecisions: emptyDecisions,
    validateDecisions: validateDecisions,
    chipState: chipState,
    canUseChip: canUseChip,
    transfersAreFree: transfersAreFree,
    validateTransfer: validateTransfer,
    pointsCost: pointsCost,
    nextTransferCost: nextTransferCost,
    freeTransfersEnd: freeTransfersEnd,
    applyDecisions: applyDecisions,
    storageKey: storageKey,
    memoryBackend: memoryBackend,
    createStore: createStore,
  };
});
