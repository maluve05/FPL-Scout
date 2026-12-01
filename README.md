# FPL Scout

[Try the live dashboard](https://t3hj.github.io/FPL-Scout/)

Fantasy Premier League scout and helper — form, fixtures, value, transfers and captain picks, built on the official FPL API.

**Status:** Live data, Gameweek 13 next (deadline Tue 1 Dec 2026, 18:30).

![FPL Scout dashboard](docs/screenshot-desktop.png)

## What it does

- Shows your squad with live prices, form, next fixtures and injury status
- Ranks the best players to watch by form, value, fixture difficulty, expected goals/assists and ICT index
- Suggests transfers that respect the FPL rules (budget, 3-per-club, 15 players)
- Picks a captain for the next gameweek, from your squad and from the wider pool
- Records your weekly decisions (transfers, rolls, chips, captain) in a "My week" section and recomputes the whole page from them
- Picks your starting XI and bench in auto-sub order for the gameweek, from your squad after your My week decisions — with swaps you control
- Maps fixture difficulty for the next five gameweeks, including blank and double gameweeks
- Exports a dashboard for GitHub Pages

## Data source

The official Fantasy Premier League API — free, keyless, no account needed:

- `https://fantasy.premierleague.com/api/bootstrap-static/` — players, teams, gameweeks
- `https://fantasy.premierleague.com/api/fixtures/` — fixtures with difficulty ratings
- `https://fantasy.premierleague.com/api/entry/{id}/` — manager info, picks and history (only when an entry ID is set)
- `https://fantasy.premierleague.com/api/element-summary/{player_id}/` — per-player fixtures and history

No scraping, no paid services, no API keys. All data is cached locally in `data/fpl.db`, so commands work offline after a refresh.

## Your team

Your squad lives in `config/team.yaml` as a snapshot (taken 27 Nov 2026, after the GW12 transfers). The same file has an `entry_id` field, currently set to 522419, so the app pulls the live squad from the official API instead:

- **Entry ID set:** the squad comes from `entry/{id}/event/{current gameweek}/picks/`. The bank comes from the entry, the chips from the chip history, and the free transfers are rebuilt from the transfer history (one free transfer per gameweek, banked up to four, each extra transfer costing four points). The snapshot is only a fallback if the API call fails.
- **No entry ID set:** the app uses the snapshot squad and matches each player to the live API by name and club, so prices, form and status are always current.

To find your entry ID, open your team on the FPL site — the number in the URL after `/entry/` is your ID, e.g. `fantasy.premierleague.com/entry/1234567/event/13/`.

One caveat: transfers you make in the FPL app between deadlines are invisible to the API until the next gameweek's picks exist, so the dashboard only learns about them after the deadline. Record them in My week in the meantime — that is where your planned transfers live.

The snapshot still records the bank (£3.3m), free transfers (0), and chips used (wildcard GW6, free hit GW4; bench boost and triple captain still available) as the fallback values. The live pull corrected the free transfers from 0 to 1 for GW13.

## Use it with your own team

Anyone can use this dashboard with their own FPL team — no server, no account, no cost. Two ways:

**1. Load your team in the browser.** The dashboard has a "Load my team" box above the team section. Paste your FPL entry ID (the number in your team URL) and it loads your live squad, then runs the same starting XI, transfers and captain logic on it. Your decisions for that team save in your own browser only, under a separate key, so they never touch the default team's decisions. Use "Back to the default team" to return.

The catch: the FPL API does not send CORS headers, so a page on GitHub Pages cannot call it directly. The three small entry calls (picks, entry, history) go through the AllOrigins public proxy (`api.allorigins.win/get`), and the player data (form, fixtures, prices) comes from this dashboard's own `data.json`, which the daily refresh keeps current. The proxy is a free third-party service with no uptime promise — it was verified working, but it has also returned errors, so if a load fails the page says so plainly and keeps showing the default team. That is the documented fallback, not a bug.

**2. Fork the repo for your own copy.** This is the reliable route: fork the repo, set your own `entry_id` in `config/team.yaml`, enable GitHub Pages on the `docs/` folder, and the daily workflow pulls your live squad, bank, chips and free transfers and publishes your dashboard every morning at 07:00 UTC. Everything else — the scout list, captain picks, transfers, My week — works exactly as it does here.

## My week

The dashboard has a "My week" section at the top. Each gameweek you record your decisions there and the whole page updates from them:

- **Transfers** — pick a player out and a player in (from the scout list or the suggested swaps). The cost is shown before you add it: free if you have a free transfer banked, −4 points per extra transfer. A transfer that would take the bank negative, break the 3-per-club rule, use the wrong position or bring in an injured player is blocked, with the reason shown.
- **Roll** — bank a free transfer for next week (max 4 banked). You cannot roll and transfer in the same week.
- **Chips** — tap to use Wildcard, Free Hit, Bench Boost or Triple Captain. Only one chip per gameweek; chips already used in earlier weeks are shown as used. Wildcard and Free Hit make that week's transfers free; Triple Captain doubles the captain's score.
- **Captain** — override the scout's pick with your own. The hero card, the alternates and the stat strip all follow your pick.
- **Undo and reset** — every recorded decision can be removed, and the week can be reset entirely.

The page recomputes everything from your decisions: free transfers left, bank, squad (new signings are flagged NEW), the captain pick and the transfer suggestions (sold players are removed and the remaining swaps are re-checked against your new bank).

Decisions are saved in your browser (localStorage), keyed per gameweek, so they survive reloads on that device. They are not synced yet — see below.

## Starting XI & bench

The dashboard has a "Starting XI & bench" section, right after My week. It recommends your best 11 starters and your bench in auto-sub order (1st to 4th sub) for the current gameweek, from your squad *after* your My week decisions — a transferred-in player is eligible, a transferred-out player is gone.

- **How players are ranked** — by the same expected-output formula as the captain picks: `(form + 1) × (6 − difficulty) / 3 + 2 × xGI/90`, where difficulty is this gameweek's fixture difficulty (1–5) and xGI/90 comes from the scout list when the player is on it. Each pick shows a one-line reason (form, fixture, xGI/90).
- **Formation** — the picker tries all seven FPL-legal formations (3-4-3, 3-5-2, 4-3-3, 4-4-2, 4-5-1, 5-3-2, 5-4-1: 1 GK, 3–5 defenders, 3–5 midfielders, 1–3 forwards) and takes the one with the highest total score. The formation and the model total are shown at the top.
- **Availability** — injured players never start, players with no fixture this gameweek score 0 and are benched, doubtful players are marked down (×0.75) and congested ones slightly (×0.9).
- **Captain** — your captain (your override, or the scout's pick) is always among the starters, marked with the ★ Captain badge. If the recommendation left them out, the lowest-scoring starter in their position is benched instead and the swap is flagged.
- **Your swaps** — tap Swap on any starter to swap in a bench player. Same-position swaps always work; cross-position swaps work when the formation stays legal. Your swaps are saved for the gameweek in the same decisions object as My week (`decisions.xi` in `docs/decisions.js`), each with an undo, plus a reset for the XI alone. The captain can't be swapped out — change the armband in My week instead.
- **Bench order** — the four non-starters, highest expected points first. The note under the bench explains the auto-sub rules: subs come on in order, but only if the formation stays legal — a goalkeeper only replaces a goalkeeper.

New signings have no fixture on their squad row, so the picker uses their 3-week fixture average from the scout list instead (or an average fixture if even that is missing) — the reason line says so. The model is a form-and-fixture guide, not a projection engine: it does not know about team news, line-up leaks or European/cup rotation beyond the congestion flag.

### Syncing decisions to the repo (next step)

The decision state is one versioned JSON object (see `docs/decisions.js` — `emptyDecisions`), and the same shape is the future repo file `docs/decisions.json`. The plan, in order:

1. **Copy-and-commit (recommended first step):** the dashboard gets a "Copy decisions JSON" button. You paste it into `docs/decisions.json` on github.com and commit. No new infrastructure, no tokens, uses your existing GitHub login.
2. **The daily workflow reads it:** `export` merges `docs/decisions.json` into `data.json` (as `team.decisions`), so the dashboard's starting bank, free transfers and squad already reflect last week's decisions on every device — the page loads the repo decisions as its base state and localStorage holds only newer, unsynced edits (marked "not synced yet").
3. **Later, optional:** a `workflow_dispatch` workflow that takes the decisions JSON as an input, so you can save from the Actions tab instead of editing a file.

Why this order: the page code does not change — only the storage backend gains a "remote" source — and nothing needs a server, a token or a paid service. Until then, each week starts from the dashboard's bank and free transfers, so after the deadline update `config/team.yaml` (squad, bank, free transfers, chips) to match what you actually did, or the next week's starting numbers will be stale.

## Setup

```bash
pip install -r requirements.txt
python run.py refresh   # first run: fetch players, teams, gameweeks, fixtures
```

## Commands

```text
$ python run.py refresh
$ python run.py team
$ python run.py scout [--position GK|DEF|MID|FWD] [--max-price 8.0] [--limit 20] [--weeks 3]
$ python run.py transfers
$ python run.py captain
$ python run.py fixtures [--weeks 5]
$ python run.py export
```

### team

Your squad with live price, form, next fixture and difficulty, status and injury news from the FPL API, plus total squad value and bank.

### scout

Best players to watch, ranked by a transparent score:

```
score = 2 × form + 10 × value + 2 × fixture ease + 8 × expected goal involvements per 90 + 0.15 × ICT per game
```

- **form** — the FPL form figure (rolling points per game)
- **value** — points per game per £m
- **fixture ease** — 6 minus the average difficulty of the next 3 gameweeks (difficulty 1–5, lower is easier)
- **expected goal involvements per 90** — expected goals + expected assists, per 90 minutes
- **ICT per game** — the FPL ICT index divided by games played (capped at 20)

Players need at least 90 minutes played to rank. Injured players are excluded; doubtful players are flagged and stay in the list. Rotation risk is flagged when a club has three league games inside a week — the FPL API does not publish European or cup fixtures, so midweek cup games are not visible to the scout and are noted as such.

### transfers

Who to consider selling (injured or doubtful, cold form, hard fixtures) and realistic replacements: same position, within budget (replacement cost ≤ outgoing player's cost + bank), and respecting the 3-per-club rule. Every suggestion is checked against the FPL rules before it is shown — a transfer that breaks a rule is never suggested.

### captain

Captain picks for the next gameweek, from your squad and from the wider pool, each with a one-line reason. The score weights recent form and expected goal involvements against the difficulty of the next fixture.

### fixtures

Fixture difficulty for every club over the next five gameweeks, the best and worst runs, and blank (0 fixtures) or double (2 fixtures) gameweeks where the fixture list shows them. Fixture data covers Premier League games only.

## Dashboard

```bash
python run.py export   # writes docs/data.json
```

`docs/index.html` reads `docs/data.json` and shows your team, your starting XI and bench, the top scout picks, the captain pick, fixture runs and the next deadline with a countdown. Enable GitHub Pages on the `docs/` folder to publish it.

`data.json` also carries a `players` array — every player with the scout numbers (form, value, fixture ease, xGI/90, ICT/game, score, reason), status, minutes and next fixture. That is what the "Load my team" box builds a foreign squad from, so only the three small entry calls travel over the proxy.

## Scheduled refresh

`.github/workflows/refresh.yml` refreshes the data and re-exports the dashboard daily at 07:00 UTC (and can be run by hand from the Actions tab). The SQLite cache stays gitignored — only `docs/data.json` is committed back.

The refresh is guarded against publishing bad data. On 30 Nov 2026 the refresh did land — but at 20:00 UTC, not the scheduled 07:00, and the run before it landed at 16:03 on 29 Nov. The workflow file schedules 07:00 UTC (`0 7 * * *`), so why the runs land hours late is still unexplained and worth checking in the Actions run history; an earlier version of this section wrongly said the 30 Nov run produced no commit at all. Three guards now cover a bad export: the refresh refuses an incomplete bootstrap or fixtures payload and keeps the last good cache; the export refuses to write an empty scout list, an empty team or a missing next gameweek; and the workflow verifies `data.json` is fresh (generated in the last 15 minutes) before committing. A failed refresh leaves the previous dashboard in place and the run shows as failed, instead of silently going stale.

## Tests

```bash
python3 -m unittest discover -s tests   # Python rules (scout, transfers, captain, fixtures, config, store)
node tests/test_decisions.js            # My week decision rules and storage (no dependencies)
node tests/test_xi.js                   # Starting XI & bench picker (no dependencies)
node tests/test_foreign.js              # Load-your-team: proxy fetch, foreign team build, decision scoping (no dependencies)
```

## Notes and limits

- Prices, points, fixtures and ownership all come from the official API or the verified snapshot — nothing is invented.
- The FPL API publishes Premier League fixtures only. European and cup games are not in the feed, so rotation risk from those competitions cannot be measured here.
- Return dates in injury news are the FPL API's own text (e.g. "75% chance of playing") and are shown verbatim.
- The snapshot squad is from 27 Nov 2026. If the team changes, update `config/team.yaml` or set an entry ID.
- The "Load my team" box fetches through the AllOrigins public proxy because the FPL API sends no CORS headers. The proxy is free and unauthenticated, but it is a third-party service that sometimes fails — when it does, the page keeps the default team and says so. Forking the repo (see above) is the reliable way to follow your own team daily.
- The free transfers shown for the live squad are rebuilt from the transfer history, not published directly by the API. The rebuild follows the FPL rules (one per gameweek, banked up to four), and it corrected the snapshot's 0 to 1 for GW13.
- The bank cap of four is empirical, not the published rule: the official rule says five free transfers can be banked, and the API field `game_settings/max_extra_free_transfers` is 4. The account this dashboard was built against behaves as if the effective max total is four — on 1 Dec 2026 the FPL app showed 1 free transfer for GW13 where a cap of five would give 2. If your account behaves differently, the cap lives in `MAX_BANKED_TRANSFERS` in `src/fpl/config.py`, `docs/decisions.js` and `docs/foreign.js`.
