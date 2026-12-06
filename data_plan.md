# Data plan

Cache, then clean, then build the snapshot (as-of) feature table. Source details are in `data_sources.md`.

## 1. Cache

`src/cache.py` writes unmodified responses to `data/raw/`, skipping files already present (404s are saved as empty marker files). Large CSVs are gzipped.

```
data/raw/
  hch/history/{date}.json                 daily pools, 2021-12 to today (Jul to Sep skipped)
  nhl/games/{season}.json                 schedule with start times, all game types
  nhl/teams.json                          team id to triCode
  nhl/bios/{skater,goalie}_{season}.json  height, weight, shoots, birthdate, draft
  mp/gameByGame/{skaters,goalies}/{id}.csv.gz   career game logs, everyone active since 2019-20
  mp/all_teams.csv.gz                     team game logs
  mp/seasonSummary/{year}/*.csv           season totals
  mp/allPlayersLookup.csv
```

Seasons 2019-20 and 2020-21 are only there as feature history for the first HCH season.

We can't use the NHL stats API for per-game player stats because it caps out at 10k rows per query. MoneyPuck game logs cover it.

## 2. Clean

Problems found in the samples:

| issue | fix |
| --- | --- |
| HCH `scored` is false for every player on 144 dates | take the label from MoneyPuck goals. Elsewhere HCH and MoneyPuck disagree on only 18 of ~84k rows |
| HCH "Did not play." notes are unreliable (698 noted players actually played, and ~250 scratches have no note) | label `played` from whether MoneyPuck has a game row |
| 146 pool rows whose game was postponed after the pool was set (mostly COVID, 2021-22) | flag `no_game`, drop from the backtest |
| HCH runs pools in the playoffs (~11% of rows) | also cache MoneyPuck playoff game logs (`src/cache.py mp_playoffs`) |
| MoneyPuck career playoff files skip some seasons for some players (2021-22 rosters were short by up to 4 skaters) | fill missing playoff skater and goalie games from NHL boxscores (`src/cache.py nhl_playoff_box`, `clean.boxscores`), keeping only players with ice time. EDM's 2021-22 playoff goalies were missing entirely |
| From Dec 2021 to early 2022, HCH `team` and `opponent` both hold the home team, so away players get the wrong team | take the game from the player's MoneyPuck row. For scratched players, use his most recent team. HCH team is the last resort |
| NHL schedule keeps past games that never happened (postponed, COVID-cancelled, unneeded playoff games) | drop games that never went final: all of them in past seasons, and in the current season only those before the latest final game, so a stale cache doesn't drop played games |
| HCH "Did not play." and injury notes | no game row, so not a training row. In the backtest the pick counts as a miss |
| HCH notes like "Wrong Team" after trades | take team from the MoneyPuck game row |
| HCH gives some players a wrong id (0, negative, or stale), so they never join to a game and look like a DNP (~150 rows, mostly 2024-26) | for an unknown id, take the player with the same last name who played that day for the HCH team or against it. Raw id kept in `hch_playerId`. HCH also sometimes lists one player twice under two ids: merge to one row with all times |
| HCH pool changes during the day (`availableTimes`) | keep the list of times (`pool.times`). The backtest uses only the 12:00 AM snapshot (`midnight` in `model.load`), the pool you see before any game locks. Later snapshots add players as games lock (about half of all rows) |
| team codes: MoneyPuck uses `L.A`, `N.J`, `S.J`, `T.B` through 2020-21, HCH uses `LA` in early 2022, ARI became UTA in 2024 | map everything to the NHL triCode |
| MoneyPuck has 5 rows per game (all, 5on5, 5on4, 4on5, other) | pivot to one row per game with situation-prefixed columns |
| NHL schedule includes preseason (type 1), playoffs (3), all-star (19, 20) | keep regular season (2). Playoffs only if HCH runs then |
| date formats differ (MP int `yyyymmdd`, HCH UTC midnight, NHL Eastern) | parse all to a plain date in Eastern time |

## 3. Grain

Each row is one player in one game. The label is whether they scored at least one goal. Train on every skater-game since 2021-22, not only pool players, because that gives much more data. The HCH pools are the evaluation and selection set, joined on (date, playerId).

A player plays at most one game per day, so "as of the snapshot" means using only games before this game's date. Every rolling feature is computed per player, sorted by date, and shifted by one game.

`notebooks/walkthrough.ipynb` traces one pick (McDavid, 2021-12-18) from raw files to these tables.

Clean tables (`src/clean.py` writes them to `data/clean/*.parquet`; seasons 2019-20 onward, regular season plus playoffs, `game_type` 2 or 3):

| table | grain | rows | notes |
| --- | --- | --- | --- |
| `schedule` | game | 10.6k | includes unplayed 2026-27 games (`final` false), `start_et` |
| `player_game` | skater x game | 332k | situation columns prefixed `all_`, `ev_` (5on5), `pp_` (5on4), `pk_` (4on5). Label is `all_goals > 0`, base rate 15.1%. `source` is `nhl` for 278 playoff rows filled from boxscores (no xG) |
| `team_game` | team x game | 18k | goals, xG, shots for and against by situation |
| `goalie_game` | goalie x game | 20k | `gsax`, `starter` (most icetime, since there's no starter flag). `source` is `nhl` for 16 playoff rows filled from boxscores (no xG, so no `gsax`) |
| `player_static` | player | 3.4k | latest NHL bio, MoneyPuck lookup fills gaps |
| `pool` | date x player | 99k | `tier` (1 to 3), `times`, `gameId`, `played`, `goals`, `scored`, `no_game`, `team_mismatch`, plus raw HCH fields |

Snapshot features, all computed from games strictly before the target game:

- Scoring form: goals, ixG, shots and high-danger shots per game and per 60, as season-to-date, last 5 and 10 games, and exponentially weighted. Add prior-season rates so early-season numbers can be shrunk toward them.
- Usage: recent average TOI (projected TOI), 5on4 TOI share and its rank on the team (PP role), iceTimeRank
- Availability: days since last game and team games missed since then (injury return)
- Opponent: team xGA/60 to date, starting goalie's season GSAx and save percentage
- Context: home or away, rest days, back-to-back
- Static: age at game date, height, weight, shoots, position (from the most recent game, since players switch)

Metadata we can't get historically:

- Line and PP unit. Nothing archives them. Recent 5on4 share and iceTimeRank stand in. HCH `gamelogs` has actual lines, but only for the current day.
- Salary. None of our sources has it. CapWages or PuckPedia would need scraping, and it probably adds little once usage is in. Skip unless we want it.
- Sweater number. Only in boxscores. Not predictive, so skip.

Leakage to watch:

- Season summary files and NHL bios `currentTeamAbbrev` reflect the end of the season or today. Use them only for prior seasons or static fields.
- The opponent goalie is the actual starter. Starters are usually confirmed before puck drop, but not always, so note it as a limitation.
- MoneyPuck's xG model is fit on all seasons, which is a small, accepted leak.

## 4. Split

By season, never randomly. Each season's playoffs belong to that season (they come after it, so nothing leaks). `clean.py` writes a `split` column on every table with a season (`SPLITS` in `src/clean.py`), so every notebook uses the same split.

| split | seasons | use |
| --- | --- | --- |
| `warmup` | 2019-20 | feature history only, never a training row |
| `train` | 2020-21 to 2023-24 | EDA, model fitting, priors, scalers |
| `val` | 2024-25 | tuning, model choice, calibration |
| `test` | 2025-26 | final result, touched once |
| `live` | 2026-27 | forward test as the season runs |

Rules:

- EDA only on `train`. Looking at `val` or `test` makes them less honest.
- Fit calibration on `val`, not `train` (the model is overconfident on its own training data).
- Before the test run, refit on `train` + `val` with the chosen settings.
- Report every result split by `game_type` (2 regular, 3 playoffs).

At a glance (rate = share of skater-games with a goal; pool = HCH rows with a MoneyPuck game, `no_game` excluded):

| split | type | skater-games | rate | pool rows | pool days | pool rate |
| --- | --- | --- | --- | --- | --- | --- |
| warmup | reg | 38.9k | 14.8% | | | |
| warmup | playoff | 4.7k | 13.7% | | | |
| train | reg | 172.8k | 15.1% | 46.6k | 482 | 17.8% |
| train | playoff | 12.6k | 14.6% | 6.7k | 136 | 15.4% |
| val | reg | 47.2k | 14.9% | 18.5k | 178 | 16.6% |
| val | playoff | 3.1k | 15.3% | 1.7k | 46 | 20.0% |
| test | reg | 47.2k | 15.2% | 17.1k | 167 | 17.4% |
| test | playoff | 3.0k | 14.9% | 1.8k | 44 | 14.5% |
| live | reg | 2.5k (to 2026-10-09) | 15.1% | 0.8k | 9 | 18.3% |

Pool per day and tier hit rate (played rows):

| split | type | players per tier per day (median) | tier 1 / 2 / 3 hit rate |
| --- | --- | --- | --- |
| train | reg | 33 / 33 / 34 | 28.1 / 16.3 / 8.8% |
| train | playoff | 14 / 15 / 14 | 26.2 / 12.7 / 7.0% |
| val | reg | 37 / 36 / 39 | 25.7 / 16.2 / 7.4% |
| val | playoff | 10 / 14 / 14 | 28.6 / 19.1 / 12.7% |
| test | reg | 35 / 35 / 41 | 26.4 / 16.7 / 9.6% |
| test | playoff | 14 / 15 / 12 | 23.9 / 11.0 / 8.9% |


## Updating the cache

`src/cache.py refresh` re-pulls only the current season (summaries, team logs, game logs of players in this season's summary) and the last 7 days of HCH pools, then fetches anything new. Past seasons are final. For a new season, bump `SEASONS` in `src/cache.py`.

## Next

1. Cache and clean tables done
2. `src/features.py` built (`features.build`, names are `<stat>_<scope>`). Next: join onto the pools, model, calibrate
3. `src/model.py`: one elastic-net logistic regression per tier on played pool rows, tuned on val. `notebooks/model.ipynb` runs val (fit on train) and test (refit on train + val) with a Tims-points and streak backtest. Next: calibrate on val, lineup check
