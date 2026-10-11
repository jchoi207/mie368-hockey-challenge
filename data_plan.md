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
| HCH "Did not play." notes are unreliable (566 noted players actually played, and ~250 scratches have no note) | label `played` from whether MoneyPuck has a game row |
| 146 pool rows whose game was postponed after the pool was set (mostly COVID, 2021-22) | flag `no_game`, drop from the backtest |
| HCH runs pools in the playoffs (~11% of rows) | also cache MoneyPuck playoff game logs (`src/cache.py mp_playoffs`) |
| MoneyPuck career playoff files skip some seasons for some players (2021-22 rosters were short by up to 4 skaters) | fill missing playoff player-games from NHL boxscores (`src/cache.py nhl_playoff_box`) |
| From Dec 2021 to early 2022, HCH `team` and `opponent` both hold the home team, so away players get the wrong team | take the game from the player's MoneyPuck row. For scratched players, use his most recent team. HCH team is the last resort |
| NHL schedule keeps past games that never happened (postponed, COVID-cancelled, unneeded playoff games) | drop past games that never went final |
| HCH "Did not play." and injury notes | no game row, so not a training row. In the backtest the pick counts as a miss |
| HCH notes like "Wrong Team" after trades | take team from the MoneyPuck game row |
| HCH pool changes during the day (`availableTimes`) | keep the list of times. A player is eligible if listed at any time that day |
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
| `player_game` | skater x game | 332k | situation columns prefixed `all_`, `ev_` (5on5), `pp_` (5on4), `pk_` (4on5). Label is `all_goals > 0`, base rate 15.1%. `source` is `nhl` for 279 playoff rows filled from boxscores (no xG) |
| `team_game` | team x game | 18k | goals, xG, shots for and against by situation |
| `goalie_game` | goalie x game | 20k | `gsax`, `starter` (most icetime, since there's no starter flag) |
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

Build the clean tables first, split afterwards, by season and never randomly. Anything fitted (priors, league averages, scalers, calibration) is fit on train only.

| split | seasons |
| --- | --- |
| warm-up (features only) | 2019-20 |
| train | 2020-21 to 2023-24 |
| validation | 2024-25 |
| test (touched once) | 2025-26 |
| live forward test | 2026-27 |

Report validation and test results on all skater-games and on the pool subset. 2020-21 (56 games, regional divisions) could move to warm-up.

## Updating the cache

`src/cache.py refresh` re-pulls only the current season (summaries, team logs, game logs of players in this season's summary) and the last 7 days of HCH pools, then fetches anything new. Past seasons are final. For a new season, bump `SEASONS` in `src/cache.py`.

## Next

1. Cache and clean tables done
2. `src/features.py`: build the as-of feature table and join the pools
