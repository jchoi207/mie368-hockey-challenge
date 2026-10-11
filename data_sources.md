# Data sources

Probed 2026-10-10. All three proposal sources are accessible without auth. Fetchers in `src/sources.py`.

## NHL API

`api-web.nhle.com/v1` (game data) and `api.nhle.com/stats/rest` (aggregate stats). Plain GET, JSON.

- `schedule/{date}`: games for a week, with game IDs
- `gamecenter/{id}/boxscore`: per-player goals, shots, TOI, PP goals
- `gamecenter/{id}/play-by-play`: events with coordinates
- `player/{id}/game-log/{season}/2`: one player's season, game by game

`nhl-api-py` wraps the same endpoints. Player IDs match MoneyPuck and Challenge Helper.

## MoneyPuck

Static CSVs, no rate limit seen.

- `moneypuck/playerData/careers/gameByGame/regular/skaters/{id}.csv`: per-game xG, shots, goals, icetime, split by situation (all, 5on5, 5on4, ...). Most useful file for pre-game features and the scored label.
- `seasonSummary/{year}/regular/{skaters,goalies,lines,teams}.csv`: season totals, 2008 to 2026
- `peter-tanner.com/moneypuck/downloads/shots_{year}.zip`: shot-level data (~20 MB per season), 2007 to 2026
- Data dictionaries at `peter-tanner.com/moneypuck/downloads/MoneyPuckDataDictionaryForPlayers.csv` and `MoneyPuck_Shot_Data_Dictionary.csv`

`year` is the season start (2024 = 2024-25).

## Hockey Challenge Helper

Undocumented JSON API at `api.hockeychallengehelper.com/api`, found in the site's JS bundle. Returns 403 unless the request sends `Origin: https://hockeychallengehelper.com`.

- `history?datetime=yyyy-mm-ddT17:00:00.000Z`: the three pick lists for a past date. Each player has `nhlPlayerId`, team, opponent, `scored`, injury note, and `availableTimes` (pools change during the day as games lock). Off days return 404.
- `picks`, `gamelogs`, `forecast`: today's pool with season stats, line/PP assignment, and the site's own forecast

Earliest archived date is 2021-12-09 (some December 2021 dates are missing). Pools grew from ~15 to 25 per list then to ~45 by 2025. Caveats:

- For 2021-22 `opponent` equals `team` (fixed by 2022-23), so join opponent from the NHL schedule instead
- Third-party and undocumented, so pull the full history once, cache it, and keep requests slow (1 s pause in `hch_history_range`)

## Not probed

The official Tim Hortons game lives in the Tims app behind login. Challenge Helper's archive covers what we need, so we don't need it.
