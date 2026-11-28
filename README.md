# FPL Scout

Fantasy Premier League scout and helper — form, fixtures, value, transfers and captain picks, built on the official FPL API.

**Status:** Live data, Gameweek 13 next (deadline Tue 1 Dec 2026, 18:30).

## What it does

- Shows your squad with live prices, form, next fixtures and injury status
- Ranks the best players to watch by form, value, fixture difficulty, expected goals/assists and ICT index
- Suggests transfers that respect the FPL rules (budget, 3-per-club, 15 players)
- Picks a captain for the next gameweek, from your squad and from the wider pool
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

Your squad lives in `config/team.yaml` as a snapshot (taken 27 Nov 2026, after the GW12 transfers). The same file has an optional `entry_id` field:

- **No entry ID set (default):** the app uses the snapshot squad and matches each player to the live API by name and club, so prices, form and status are always current.
- **Entry ID set:** the app pulls your live squad, picks, chips and history from the official API instead. The snapshot is then only a fallback if the API call fails.

To find your entry ID, open your team on the FPL site — the number in the URL after `/entry/` is your ID, e.g. `fantasy.premierleague.com/entry/1234567/event/13/`.

The snapshot also records your bank (£3.3m), free transfers (0), and chips used (wildcard GW6, free hit GW4; bench boost and triple captain still available). These are updated from the API automatically when an entry ID is set.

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

Players need at least 90 minutes played to rank. Injured players are excluded; doubtful players are flagged and stay in the list. Rotation risk is flagged when a club has two league fixtures within four days — the FPL API does not publish European or cup fixtures, so midweek cup games are not visible to the scout and are noted as such.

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

`docs/index.html` reads `docs/data.json` and shows your team, the top scout picks, the captain pick, fixture runs and the next deadline with a countdown. Enable GitHub Pages on the `docs/` folder to publish it.

## Scheduled refresh

`.github/workflows/refresh.yml` refreshes the data and re-exports the dashboard daily at 07:00 UTC (and can be run by hand from the Actions tab). The SQLite cache stays gitignored — only `docs/data.json` is committed back.

## Notes and limits

- Prices, points, fixtures and ownership all come from the official API or the verified snapshot — nothing is invented.
- The FPL API publishes Premier League fixtures only. European and cup games are not in the feed, so rotation risk from those competitions cannot be measured here.
- Return dates in injury news are the FPL API's own text (e.g. "75% chance of playing") and are shown verbatim.
- The snapshot squad is from 27 Nov 2026. If the team changes, update `config/team.yaml` or set an entry ID.
