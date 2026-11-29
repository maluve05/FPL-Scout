/* Starting XI & bench — pick the best 11 from the squad for the
 * current gameweek, and order the bench for auto-subs.
 *
 * The ranking signal is the same expected-output formula the
 * captain picks use (see src/fpl/captain.py):
 *
 *     score = (form + 1) x (6 - difficulty) / 3 + 2 x xGI/90
 *
 * form is the FPL form figure, difficulty is this gameweek's
 * fixture difficulty (1-5), xGI/90 is expected goal involvements
 * per 90 from the scout list when the player is on it. A player
 * with no fixture this gameweek scores 0 and is benched. Injured
 * players are never starters. Doubtful players are marked down
 * (x0.75) and congested ones slightly (x0.9), since both raise
 * the chance of reduced minutes.
 *
 * Formations are the seven FPL-legal ones (1 GK, 3-5 DEF, 3-5 MID,
 * 1-3 FWD): 3-4-3, 3-5-2, 4-3-3, 4-4-2, 4-5-1, 5-3-2, 5-4-1.
 * The picker takes the formation with the highest total score.
 *
 * Works in the browser (window.FplXI) and under node
 * (module.exports) so the same code is tested and shipped.
 */
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.FplXI = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /* Legal FPL formations, in tie-break order: on equal totals the
   * first listed wins. 4-3-3 is the usual balanced default. */
  var FORMATIONS = [
    { def: 4, mid: 3, fwd: 3 },
    { def: 3, mid: 4, fwd: 3 },
    { def: 4, mid: 4, fwd: 2 },
    { def: 3, mid: 5, fwd: 2 },
    { def: 4, mid: 5, fwd: 1 },
    { def: 5, mid: 3, fwd: 2 },
    { def: 5, mid: 4, fwd: 1 },
  ];

  var DOUBT_FACTOR = 0.75;
  var CONGESTED_FACTOR = 0.9;

  function round1(x) {
    return Math.round(x * 10) / 10;
  }

  function clone(obj) {
    return JSON.parse(JSON.stringify(obj));
  }

  function keyOf(row) {
    return row.web_name + "|" + row.team_short;
  }

  function formationLabel(counts) {
    return counts.def + "-" + counts.mid + "-" + counts.fwd;
  }

  function isLegalFormation(counts) {
    return (
      counts.gk === 1 &&
      counts.def >= 3 && counts.def <= 5 &&
      counts.mid >= 3 && counts.mid <= 5 &&
      counts.fwd >= 1 && counts.fwd <= 3 &&
      counts.gk + counts.def + counts.mid + counts.fwd === 11
    );
  }

  function countsOf(rows) {
    var c = { gk: 0, def: 0, mid: 0, fwd: 0 };
    rows.forEach(function (r) {
      if (r.position === "GK") c.gk += 1;
      else if (r.position === "DEF") c.def += 1;
      else if (r.position === "MID") c.mid += 1;
      else if (r.position === "FWD") c.fwd += 1;
    });
    return c;
  }

  /* Is this squad row injured / doubtful? The status strings are
   * the dashboard's own words ("available", "doubtful", "injured",
   * or FPL injury news verbatim). */
  function isInjured(row) {
    return /injur/i.test(String(row.status || ""));
  }

  function isDoubtful(row, scoutRow) {
    if (/doubtful|% chance/i.test(String(row.status || ""))) return true;
    return scoutRow ? scoutRow.status === "d" : false;
  }

  /* Score one squad row for this gameweek. scoutRow is the matching
   * entry from data.scout (name + team), or null when the player is
   * not on the scout list. */
  function xiScore(row, scoutRow) {
    var form = row.form != null ? row.form : 0;
    var xgi90 = scoutRow && scoutRow.xgi90 != null ? scoutRow.xgi90 : 0;
    var difficulty = null;
    var difficultySource = "fixture";
    if (row.next_fixture && row.next_fixture.difficulty != null) {
      difficulty = row.next_fixture.difficulty;
    } else if (scoutRow && scoutRow.ease != null) {
      /* New signing: no fixture on the squad row, so use the
       * 3-week fixture average from the scout list. */
      difficulty = 6 - scoutRow.ease;
      difficultySource = "ease";
    } else if (row.isNew) {
      /* New signing with no fixture data at all: assume an
       * average fixture rather than benching a good pick. */
      difficulty = 3;
      difficultySource = "unknown";
    }
    var blank = difficulty === null;
    var injured = isInjured(row);
    var doubtful = !injured && isDoubtful(row, scoutRow);
    var congested = Boolean(scoutRow && scoutRow.congested);
    var score = 0;
    if (!blank && !injured) {
      score = (form + 1) * (6 - difficulty) / 3 + 2 * xgi90;
      if (doubtful) score *= DOUBT_FACTOR;
      if (congested) score *= CONGESTED_FACTOR;
    }
    return {
      score: round1(score),
      difficulty: difficulty,
      difficultySource: difficultySource,
      xgi90: xgi90,
      blank: blank,
      injured: injured,
      doubtful: doubtful,
      congested: congested,
    };
  }

  function xiReason(row, scored) {
    var parts = [];
    if (scored.blank) return "No fixture this gameweek";
    if (scored.injured) return "Injured — benched";
    parts.push("form " + (row.form != null ? row.form.toFixed(1) : "0.0"));
    if (row.next_fixture) {
      parts.push(
        "vs " + row.next_fixture.opponent +
        " (" + (row.next_fixture.home ? "H" : "A") + "), difficulty " +
        scored.difficulty
      );
    } else if (scored.difficultySource === "ease") {
      parts.push("fixtures ease " + (6 - scored.difficulty).toFixed(1) + " (3-week avg)");
    } else {
      parts.push("fixture unknown — assumed average");
    }
    if (scored.xgi90 > 0.05) parts.push(scored.xgi90.toFixed(2) + " xGI/90");
    if (scored.doubtful) parts.push("doubtful — marked down");
    if (scored.congested) parts.push("congested fixtures");
    return parts.join(", ");
  }

  /* Annotate each squad row with its XI score and reason, without
   * mutating the input rows. */
  function annotateRows(rows, scout) {
    var lookup = {};
    (scout || []).forEach(function (s) {
      lookup[s.name + "|" + s.team] = s;
    });
    return rows.map(function (row) {
      var copy = clone(row);
      var scored = xiScore(row, lookup[keyOf(row)] || null);
      copy.xiScore = scored.score;
      copy.xiReason = xiReason(row, scored);
      copy.xiBlank = scored.blank;
      copy.xiInjured = scored.injured;
      copy.xiDoubtful = scored.doubtful;
      return copy;
    });
  }

  function sortByScoreDesc(rows) {
    return rows.slice().sort(function (a, b) {
      return b.xiScore - a.xiScore;
    });
  }

  /* Pick the best XI from annotated rows. Injured players are left
   * out unless no legal XI exists without them (both goalkeepers
   * injured, say) — then the least-bad injured player fills in. */
  function pickXI(rows, scout, captainName) {
    var annotated = annotateRows(rows, scout);
    var byPos = { GK: [], DEF: [], MID: [], FWD: [] };
    annotated.forEach(function (r) {
      if (byPos[r.position]) byPos[r.position].push(r);
    });
    Object.keys(byPos).forEach(function (pos) {
      byPos[pos] = sortByScoreDesc(byPos[pos]);
    });

    function attempt(allowInjured) {
      var available = {};
      Object.keys(byPos).forEach(function (pos) {
        available[pos] = allowInjured
          ? byPos[pos]
          : byPos[pos].filter(function (r) { return !r.xiInjured; });
      });
      if (available.GK.length < 1 || available.DEF.length < 3 ||
          available.MID.length < 3 || available.FWD.length < 1) {
        return null;
      }
      var best = null;
      FORMATIONS.forEach(function (f) {
        if (available.DEF.length < f.def || available.MID.length < f.mid ||
            available.FWD.length < f.fwd) {
          return;
        }
        var starters = [].concat(
          available.GK.slice(0, 1),
          available.DEF.slice(0, f.def),
          available.MID.slice(0, f.mid),
          available.FWD.slice(0, f.fwd)
        );
        var total = starters.reduce(function (sum, r) {
          return sum + r.xiScore;
        }, 0);
        if (!best || total > best.total) {
          best = {
            starters: starters,
            total: round1(total),
            counts: { gk: 1, def: f.def, mid: f.mid, fwd: f.fwd },
          };
        }
      });
      return best;
    }

    var best = attempt(false) || attempt(true);
    if (!best) return null;

    var starters = best.starters;
    var starterKeys = {};
    starters.forEach(function (r) { starterKeys[keyOf(r)] = true; });
    var bench = sortByScoreDesc(annotated.filter(function (r) {
      return !starterKeys[keyOf(r)];
    }));

    /* The captain must start. If the pick left them out, swap in
     * the lowest-scoring starter of the same position. */
    var captainForced = false;
    var droppedForCaptain = null;
    if (captainName) {
      var captainRow = annotated.find(function (r) {
        return r.web_name === captainName;
      });
      if (captainRow && !starterKeys[keyOf(captainRow)]) {
        var samePos = starters
          .filter(function (r) { return r.position === captainRow.position; })
          .sort(function (a, b) { return a.xiScore - b.xiScore; });
        var drop = samePos[0];
        if (drop) {
          starters = starters.map(function (r) {
            return keyOf(r) === keyOf(drop) ? captainRow : r;
          });
          bench = sortByScoreDesc(bench
            .filter(function (r) { return keyOf(r) !== keyOf(captainRow); })
            .concat([drop]));
          captainForced = true;
          droppedForCaptain = drop.web_name;
          best.total = round1(best.total - drop.xiScore + captainRow.xiScore);
        }
      }
    }

    return {
      formation: formationLabel(best.counts),
      counts: best.counts,
      starters: starters,
      bench: bench,
      total: best.total,
      captainName: captainName || null,
      captainForced: captainForced,
      droppedForCaptain: droppedForCaptain,
    };
  }

  /* ---------- Overrides (stored in decisions.xi) ---------- */

  function isWellFormedXiSwap(t) {
    return (
      t &&
      typeof t.out === "string" && t.out &&
      typeof t.outTeam === "string" && t.outTeam &&
      typeof t.in === "string" && t.in &&
      typeof t.inTeam === "string" && t.inTeam
    );
  }

  function validateXiSwaps(raw) {
    if (!Array.isArray(raw)) return [];
    return raw.filter(isWellFormedXiSwap).map(clone);
  }

  /* Apply the user's XI swaps to a recommended pick. A swap is
   * allowed when the outgoing player is a starter, the incoming
   * player is on the bench, and the formation stays legal. The
   * captain can never be swapped out — change the captain in
   * My week instead. Anything that no longer applies (a player
   * transferred out, say) is dropped and counted as ignored. */
  function applyXiOverrides(pick, overrides, captainName) {
    var starters = pick.starters.slice();
    var bench = pick.bench.slice();
    var applied = [];
    var ignored = 0;
    validateXiSwaps(overrides).forEach(function (swap) {
      var outIdx = starters.findIndex(function (r) {
        return r.web_name === swap.out && r.team_short === swap.outTeam;
      });
      var inIdx = bench.findIndex(function (r) {
        return r.web_name === swap.in && r.team_short === swap.inTeam;
      });
      if (outIdx === -1 || inIdx === -1) {
        ignored += 1;
        return;
      }
      if (captainName && starters[outIdx].web_name === captainName) {
        ignored += 1;
        return;
      }
      var next = starters.slice();
      next[outIdx] = bench[inIdx];
      if (!isLegalFormation(countsOf(next))) {
        ignored += 1;
        return;
      }
      bench[inIdx] = starters[outIdx];
      starters = next;
      bench = sortByScoreDesc(bench);
      applied.push(swap);
    });
    var total = starters.reduce(function (sum, r) {
      return sum + r.xiScore;
    }, 0);
    return {
      formation: formationLabel(countsOf(starters)),
      counts: countsOf(starters),
      starters: starters,
      bench: bench,
      total: round1(total),
      captainName: pick.captainName,
      captainForced: pick.captainForced,
      droppedForCaptain: pick.droppedForCaptain,
      applied: applied,
      ignored: ignored,
    };
  }

  /* Bench players who can swap in for one starter while keeping
   * the formation legal. Same-position swaps always qualify. */
  function eligibleSwaps(pick, starterRow, captainName) {
    if (captainName && starterRow.web_name === captainName) return [];
    return pick.bench.filter(function (candidate) {
      if (candidate.position === starterRow.position) return true;
      var next = pick.starters.map(function (r) {
        return keyOf(r) === keyOf(starterRow) ? candidate : r;
      });
      return isLegalFormation(countsOf(next));
    });
  }

  return {
    FORMATIONS: FORMATIONS,
    formationLabel: formationLabel,
    isLegalFormation: isLegalFormation,
    countsOf: countsOf,
    xiScore: xiScore,
    xiReason: xiReason,
    annotateRows: annotateRows,
    pickXI: pickXI,
    isWellFormedXiSwap: isWellFormedXiSwap,
    validateXiSwaps: validateXiSwaps,
    applyXiOverrides: applyXiOverrides,
    eligibleSwaps: eligibleSwaps,
    keyOf: keyOf,
  };
});
