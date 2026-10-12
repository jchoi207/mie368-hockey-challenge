"""Fetchers for the three proposal data sources. Run directly to probe each one."""

import io
import time
import zipfile

import pandas as pd
import requests

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/128 Safari/537.36"
S = requests.Session()
S.headers["User-Agent"] = UA

# --- NHL API (api-web.nhle.com, api.nhle.com/stats). No auth. ---
NHL = "https://api-web.nhle.com/v1"


def nhl_schedule(date: str) -> list[dict]:
    """Games on a date (yyyy-mm-dd)."""
    week = S.get(f"{NHL}/schedule/{date}").json()["gameWeek"]
    return next((d["games"] for d in week if d["date"] == date), [])


def nhl_boxscore(game_id: int) -> dict:
    return S.get(f"{NHL}/gamecenter/{game_id}/boxscore").json()


def nhl_pbp(game_id: int) -> dict:
    return S.get(f"{NHL}/gamecenter/{game_id}/play-by-play").json()


def nhl_game_log(player_id: int, season: int, game_type: int = 2) -> pd.DataFrame:
    """season like 20242025; game_type 2 = regular, 3 = playoffs."""
    r = S.get(f"{NHL}/player/{player_id}/game-log/{season}/{game_type}")
    return pd.DataFrame(r.json()["gameLog"])


# --- MoneyPuck. Static CSV/zip files. ---
MP = "https://moneypuck.com/moneypuck/playerData"
MP_DL = "https://peter-tanner.com/moneypuck/downloads"


def mp_season_summary(season: int, kind: str = "skaters") -> pd.DataFrame:
    """season = start year (2024 -> 2024-25). kind: skaters | goalies | lines | teams."""
    return pd.read_csv(
        io.StringIO(S.get(f"{MP}/seasonSummary/{season}/regular/{kind}.csv").text)
    )


def mp_player_games(player_id: int, goalie: bool = False) -> pd.DataFrame:
    """Career game-by-game, one row per game x situation (all, 5on5, 5on4, ...)."""
    kind = "goalies" if goalie else "skaters"
    return pd.read_csv(
        io.StringIO(
            S.get(f"{MP}/careers/gameByGame/regular/{kind}/{player_id}.csv").text
        )
    )


def mp_shots(season: int) -> pd.DataFrame:
    """All shots for a season (~20 MB zip, ~120k rows)."""
    z = zipfile.ZipFile(io.BytesIO(S.get(f"{MP_DL}/shots_{season}.zip").content))
    return pd.read_csv(z.open(z.namelist()[0]))


# --- Hockey Challenge Helper. Requires Origin header or returns 403. ---
HCH = "https://api.hockeychallengehelper.com/api"
HCH_HEADERS = {
    "Origin": "https://hockeychallengehelper.com",
    "Referer": "https://hockeychallengehelper.com/",
}


def hch_get(endpoint: str, **params) -> dict | None:
    r = S.get(f"{HCH}/{endpoint}", params=params, headers=HCH_HEADERS)
    return r.json() if r.ok else None


def hch_history(date: str) -> pd.DataFrame:
    """Archived pools for a date. One row per player x list (1-3). Empty if no game day."""
    d = hch_get("history", datetime=f"{date}T17:00:00.000Z")
    if not d:
        return pd.DataFrame()
    rows = [
        {"date": date, "list": l["id"], **p}
        for l in d["playerLists"]
        for p in l["players"]
    ]
    return pd.DataFrame(rows)


def hch_history_range(start: str, end: str, pause: float = 1.0) -> pd.DataFrame:
    out = []
    for d in pd.date_range(start, end).strftime("%Y-%m-%d"):
        out.append(hch_history(d))
        time.sleep(pause)
    return pd.concat(out, ignore_index=True)


if __name__ == "__main__":
    games = nhl_schedule("2025-01-15")
    print("NHL schedule:", len(games), "games")
    box = nhl_boxscore(games[0]["id"])
    print(
        "NHL boxscore forwards:", len(box["playerByGameStats"]["homeTeam"]["forwards"])
    )
    print("NHL game log:", nhl_game_log(8478402, 20242025).shape)

    print("MP skaters 2024:", mp_season_summary(2024).shape)
    print("MP player games:", mp_player_games(8478402).shape)

    h = hch_history("2025-01-15")
    print("HCH history:", h.shape, h.groupby("list").size().to_dict())
    print("HCH today picks:", bool(hch_get("picks")))
