"""Download raw source files to data/raw, unmodified (large CSVs gzipped). Skips files already cached.

uv run python src/cache.py            # everything
uv run python src/cache.py hch nhl    # subset: hch | nhl | mp | mp_games | mp_playoffs | nhl_playoff_box
uv run python src/cache.py refresh    # later: re-pull current season + recent days only
"""

import gzip
import json
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

from sources import HCH, HCH_HEADERS, MP, S

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
SEASONS = range(
    2019, 2027
)  # start years. 2019-21 are warm-up history for features; HCH starts 2021-12
PAUSE = 0.5


def fetch(url: str, path: Path, gz: bool = False, force: bool = False, **kw) -> bool:
    """Save response body to path. Returns True if a request was made."""
    if path.exists() and not force:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(5):
        try:
            r = S.get(url, timeout=120, **kw)
            break
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(30 * (attempt + 1))
    if r.status_code == 404:
        path.write_bytes(b"")  # marker: checked, nothing there
    else:
        r.raise_for_status()
        path.write_bytes(gzip.compress(r.content) if gz else r.content)
    time.sleep(PAUSE)
    return True


def hch():
    """Daily pool archive. Skips Jul-Sep (no games)."""
    days = [
        d for d in pd.date_range("2021-12-01", date.today()) if d.month not in (7, 8, 9)
    ]
    for i, d in enumerate(days):
        ds = d.strftime("%Y-%m-%d")
        fetch(
            f"{HCH}/history?datetime={ds}T17:00:00.000Z",
            RAW / "hch" / "history" / f"{ds}.json",
            headers=HCH_HEADERS,
        )
        if i % 100 == 0:
            print(f"hch {ds} ({i}/{len(days)})", flush=True)


def nhl():
    """Schedule (with start times), team ids, and player bios per season."""
    b = "https://api.nhle.com/stats/rest/en"
    fetch(f"{b}/team", RAW / "nhl" / "teams.json")
    for y in SEASONS:
        sid = f"{y}{y + 1}"
        fetch(
            f"{b}/game",
            RAW / "nhl" / "games" / f"{sid}.json",
            params={"cayenneExp": f"season={sid}"},
        )
        for kind in ("skater", "goalie"):
            fetch(
                f"{b}/{kind}/bios",
                RAW / "nhl" / "bios" / f"{kind}_{sid}.json",
                params={
                    "isAggregate": "false",
                    "cayenneExp": f"seasonId={sid}",
                    "limit": -1,
                },
            )
    print("nhl done", flush=True)


def mp():
    """Season summaries, player lookup, team game-by-game."""
    fetch(f"{MP}/playerBios/allPlayersLookup.csv", RAW / "mp" / "allPlayersLookup.csv")
    fetch(
        f"{MP}/careers/gameByGame/all_teams.csv",
        RAW / "mp" / "all_teams.csv.gz",
        gz=True,
    )
    for y in SEASONS:
        for kind in ("skaters", "goalies", "teams"):
            fetch(
                f"{MP}/seasonSummary/{y}/regular/{kind}.csv",
                RAW / "mp" / "seasonSummary" / str(y) / f"{kind}.csv",
            )
    print("mp done", flush=True)


def mp_games():
    """Career game-by-game per player, for everyone in a season summary since 2019. Run mp() first."""
    for kind in ("skaters", "goalies"):
        ids = set()
        for y in SEASONS:
            ids |= set(
                pd.read_csv(
                    RAW / "mp" / "seasonSummary" / str(y) / f"{kind}.csv",
                    usecols=["playerId"],
                ).playerId
            )
        for i, pid in enumerate(sorted(ids)):
            fetch(
                f"{MP}/careers/gameByGame/regular/{kind}/{pid}.csv",
                RAW / "mp" / "gameByGame" / kind / f"{pid}.csv.gz",
                gz=True,
            )
            if i % 100 == 0:
                print(f"mp_games {kind} {i}/{len(ids)}", flush=True)


def mp_playoffs():
    """Playoff summaries and game-by-game for everyone who played playoffs since 2019. HCH runs pools in the playoffs."""
    for y in SEASONS:
        for kind in ("skaters", "goalies"):
            fetch(
                f"{MP}/seasonSummary/{y}/playoffs/{kind}.csv",
                RAW / "mp" / "seasonSummary" / str(y) / f"{kind}_playoffs.csv",
            )
    for kind in ("skaters", "goalies"):
        ids = set()
        for y in SEASONS:
            f = RAW / "mp" / "seasonSummary" / str(y) / f"{kind}_playoffs.csv"
            if f.stat().st_size:
                ids |= set(pd.read_csv(f, usecols=["playerId"]).playerId)
        for i, pid in enumerate(sorted(ids)):
            fetch(
                f"{MP}/careers/gameByGame/playoffs/{kind}/{pid}.csv",
                RAW / "mp" / "gameByGame" / f"{kind}_playoffs" / f"{pid}.csv.gz",
                gz=True,
            )
            if i % 100 == 0:
                print(f"mp_playoffs {kind} {i}/{len(ids)}", flush=True)


def nhl_playoff_box():
    """Boxscores for every playoff game. MoneyPuck career playoff files miss some seasons for some players
    (e.g. 2021-22 for players who changed teams after), so clean.py fills those player-games from here.
    """
    for f in sorted((RAW / "nhl" / "games").glob("*.json")):
        games = [
            g
            for g in json.loads(f.read_text())["data"]
            if g["gameType"] == 3 and g["gameStateId"] == 7
        ]
        for g in games:
            fetch(
                f"https://api-web.nhle.com/v1/gamecenter/{g['id']}/boxscore",
                RAW / "nhl" / "boxscore" / f"{g['id']}.json",
            )
    print("nhl_playoff_box done", flush=True)


def refresh(days_back: int = 7):
    """Re-download only what can change: current season files and recent HCH days.
    Past seasons are final. Players new this season get picked up by mp_games() afterwards.
    """
    y = max(SEASONS)
    sid = f"{y}{y + 1}"
    b = "https://api.nhle.com/stats/rest/en"
    fetch(
        f"{b}/game",
        RAW / "nhl" / "games" / f"{sid}.json",
        force=True,
        params={"cayenneExp": f"season={sid}"},
    )
    for kind in ("skaters", "goalies", "teams"):
        fetch(
            f"{MP}/seasonSummary/{y}/regular/{kind}.csv",
            RAW / "mp" / "seasonSummary" / str(y) / f"{kind}.csv",
            force=True,
        )
    fetch(
        f"{MP}/careers/gameByGame/all_teams.csv",
        RAW / "mp" / "all_teams.csv.gz",
        gz=True,
        force=True,
    )
    for kind in ("skaters", "goalies"):
        for stype, suffix in (("regular", ""), ("playoffs", "_playoffs")):
            summ = RAW / "mp" / "seasonSummary" / str(y) / f"{kind}{suffix}.csv"
            if stype == "playoffs":
                fetch(f"{MP}/seasonSummary/{y}/playoffs/{kind}.csv", summ, force=True)
            if summ.stat().st_size == 0:  # e.g. playoffs not started
                continue
            ids = pd.read_csv(summ, usecols=["playerId"]).playerId.unique()
            for i, pid in enumerate(sorted(ids)):
                fetch(
                    f"{MP}/careers/gameByGame/{stype}/{kind}/{pid}.csv",
                    RAW / "mp" / "gameByGame" / f"{kind}{suffix}" / f"{pid}.csv.gz",
                    gz=True,
                    force=True,
                )
                if i % 100 == 0:
                    print(f"refresh {kind}{suffix} {i}/{len(ids)}", flush=True)
    # recent pools: scored flags fill in after games end, and new dates past the last cache
    for d in pd.date_range(end=date.today(), periods=days_back):
        ds = d.strftime("%Y-%m-%d")
        fetch(
            f"{HCH}/history?datetime={ds}T17:00:00.000Z",
            RAW / "hch" / "history" / f"{ds}.json",
            force=True,
            headers=HCH_HEADERS,
        )
    hch()
    mp_games()
    nhl_playoff_box()


if __name__ == "__main__":
    steps = {
        "hch": hch,
        "nhl": nhl,
        "mp": mp,
        "mp_games": mp_games,
        "mp_playoffs": mp_playoffs,
        "nhl_playoff_box": nhl_playoff_box,
        "refresh": refresh,
    }
    for name in sys.argv[1:] or steps:
        steps[name]()
