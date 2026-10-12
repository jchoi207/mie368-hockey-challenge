"""Raw files in data/raw -> clean parquet tables in data/clean. See data_plan.md for the fixes applied.

uv run python src/clean.py && uv run pytest
"""

import json
import subprocess
from datetime import datetime
from functools import cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1] / "data"
RAW, CLEAN = ROOT / "raw", ROOT / "clean"
FIRST_SEASON = 2019  # start year

# MoneyPuck pre-2021 codes and early-2022 HCH codes -> NHL triCode
TEAM_MAP = {
    "L.A": "LAK",
    "N.J": "NJD",
    "S.J": "SJS",
    "T.B": "TBL",
    "LA": "LAK",
    "NJ": "NJD",
    "SJ": "SJS",
    "TB": "TBL",
}
SITS = {"all": "all", "5on5": "ev", "5on4": "pp", "4on5": "pk"}
# season start year -> split. Each season's playoffs go with it. EDA on train only, test touched once.
SPLITS = {
    2019: "warmup",
    2020: "train",
    2021: "train",
    2022: "train",
    2023: "train",
    2024: "val",
    2025: "test",
    2026: "live",
}


def team(s: pd.Series) -> pd.Series:
    return s.replace(TEAM_MAP)


def game_type(game_id: pd.Series) -> pd.Series:
    """2024020501 -> 2 (regular), 2024030111 -> 3 (playoffs)."""
    return (game_id // 10_000 % 100).astype("int8")


def split(season: pd.Series) -> pd.Series:
    return season.map(SPLITS).astype(
        pd.CategoricalDtype(["warmup", "train", "val", "test", "live"], ordered=True)
    )


def read_gz_dir(d: Path, usecols=None) -> pd.DataFrame:
    """Concatenate cached MoneyPuck game logs, keeping seasons >= FIRST_SEASON."""
    out = []
    for f in sorted(d.glob("*.csv.gz")):
        if f.stat().st_size == 0:
            continue
        df = pd.read_csv(f, usecols=usecols)
        out.append(df[df.season >= FIRST_SEASON])
    return pd.concat(out, ignore_index=True)


def mp_keys(df: pd.DataFrame, team_col: str) -> pd.DataFrame:
    """Common key columns for MoneyPuck game rows."""
    return pd.DataFrame(
        {
            "gameId": df.gameId,
            "season": df.season.astype("int16"),
            "game_type": game_type(df.gameId),
            "date": pd.to_datetime(df.gameDate.astype(str), format="%Y%m%d"),
            "team": team(df[team_col]),
            "opp": team(df.opposingTeam),
            "home": df.home_or_away.eq("HOME"),
        }
    )


def pivot_situations(
    df: pd.DataFrame, keys: list[str], sit_cols: dict, all_cols: dict
) -> pd.DataFrame:
    """5 rows per game (one per situation) -> 1 row, columns prefixed all_/ev_/pp_/pk_."""
    df = df[df.situation.isin(SITS)]
    wide = df.pivot_table(
        index=keys, columns="situation", values=list(sit_cols), aggfunc="first"
    )
    wide.columns = [f"{SITS[s]}_{sit_cols[c]}" for c, s in wide.columns]
    extra = (
        df[df.situation == "all"]
        .set_index(keys)[list(all_cols)]
        .rename(columns=lambda c: f"all_{all_cols[c]}")
    )
    return wide.join(extra).reset_index()


# ---------- tables ----------


def schedule() -> pd.DataFrame:
    tri = {
        t["id"]: t["triCode"]
        for t in json.loads((RAW / "nhl" / "teams.json").read_text())["data"]
    }
    rows = []
    for f in sorted((RAW / "nhl" / "games").glob("*.json")):
        rows += json.loads(f.read_text())["data"]
    g = pd.DataFrame(rows)
    g = g[g.gameType.isin([2, 3])]
    out = pd.DataFrame(
        {
            "gameId": g.id,
            "season": (g.season // 10_000).astype("int16"),
            "game_type": g.gameType.astype("int8"),
            "date": pd.to_datetime(g.gameDate),
            "start_et": pd.to_datetime(g.easternStartTime),
            "home": g.homeTeamId.map(tri),
            "away": g.visitingTeamId.map(tri),
            "home_score": g.homeScore,
            "away_score": g.visitingScore,
            "final": g.gameStateId.eq(7),
        }
    )
    # games that never went final: postponed, cancelled, unneeded playoff games ("if necessary" game 7s etc.).
    # In the current season only games before the latest final one count, so a stale cache doesn't drop played games.
    dead = ~out.final & (
        (out.season < out.season.max()) | (out.date < out.date[out.final].max())
    )
    return out[~dead].sort_values("gameId").reset_index(drop=True)


SK_SIT = {
    "icetime": "toi",
    "iceTimeRank": "toi_rank",
    "I_F_goals": "goals",
    "I_F_xGoals": "ixg",
    "I_F_shotsOnGoal": "sog",
    "I_F_unblockedShotAttempts": "fenwick",
    "I_F_highDangerShots": "hd_shots",
    "I_F_highDangerxGoals": "hd_ixg",
    "I_F_points": "points",
    "OnIce_F_xGoals": "onice_xgf",
    "OnIce_F_goals": "onice_gf",
    "OnIce_A_xGoals": "onice_xga",
}
SK_ALL = {
    "shifts": "shifts",
    "gameScore": "game_score",
    "onIce_xGoalsPercentage": "onice_xg_pct",
    "I_F_primaryAssists": "a1",
    "I_F_secondaryAssists": "a2",
    "I_F_shotAttempts": "corsi",
    "I_F_rebounds": "rebounds",
    "I_F_reboundGoals": "rebound_goals",
    "I_F_lowDangerShots": "ld_shots",
    "I_F_mediumDangerShots": "md_shots",
    "I_F_oZoneShiftStarts": "oz_starts",
    "I_F_dZoneShiftStarts": "dz_starts",
    "I_F_neutralZoneShiftStarts": "nz_starts",
    "I_F_flyShiftStarts": "fly_starts",
    "penaltiesDrawn": "pen_drawn",
    "penalties": "pen_taken",
    "I_F_hits": "hits",
    "faceoffsWon": "fo_won",
    "faceoffsLost": "fo_lost",
}


def player_game() -> pd.DataFrame:
    base = [
        "playerId",
        "season",
        "gameId",
        "playerTeam",
        "opposingTeam",
        "home_or_away",
        "gameDate",
        "position",
        "situation",
    ]
    cols = base + list(SK_SIT) + list(SK_ALL)
    dirs = [RAW / "mp" / "gameByGame" / d for d in ("skaters", "skaters_playoffs")]
    raw = pd.concat(
        [read_gz_dir(d, cols) for d in dirs if d.exists()], ignore_index=True
    )
    raw = raw.drop_duplicates(["playerId", "gameId", "situation"])
    keys = mp_keys(raw, "playerTeam")
    raw = pd.concat(
        [
            raw[["playerId", "position", "situation"] + list(SK_SIT) + list(SK_ALL)],
            keys,
        ],
        axis=1,
    )
    k = [
        "playerId",
        "gameId",
        "season",
        "game_type",
        "date",
        "team",
        "opp",
        "home",
        "position",
    ]
    pg = pivot_situations(raw, k, SK_SIT, SK_ALL).assign(source="mp")
    box = boxscores()[0]
    box = box[
        ~box.set_index(["playerId", "gameId"]).index.isin(
            pg.set_index(["playerId", "gameId"]).index
        )
    ]
    return (
        pd.concat([pg, box], ignore_index=True)
        .sort_values(["playerId", "date"])
        .reset_index(drop=True)
    )


def mmss(t: str) -> int:
    m, sec = t.split(":")
    return int(m) * 60 + int(sec)


@cache
def boxscores() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Playoff (skater, goalie) rows from NHL boxscores, to fill gaps in MoneyPuck's career playoff files. No xG.
    Only players with ice time: boxscores also list dressed players who never got on (e.g. a backup goalie).
    """
    sk, gl = [], []
    for f in sorted((RAW / "nhl" / "boxscore").glob("*.json")):
        b = json.loads(f.read_text())
        for side, other, home in (
            ("homeTeam", "awayTeam", True),
            ("awayTeam", "homeTeam", False),
        ):
            keys = {
                "gameId": b["id"],
                "season": b["season"] // 10_000,
                "game_type": 3,
                "date": b["gameDate"],
                "team": b[side]["abbrev"],
                "opp": b[other]["abbrev"],
                "home": home,
            }
            stats = b["playerByGameStats"][side]
            for p in stats["forwards"] + stats["defense"]:
                sk.append(
                    {
                        "playerId": p["playerId"],
                        **keys,
                        "position": p["position"],
                        "all_toi": mmss(p["toi"]),
                        "all_goals": p["goals"],
                        "all_points": p["points"],
                        "all_sog": p["sog"],
                        "all_hits": p["hits"],
                        "all_shifts": p["shifts"],
                        "pp_goals": p["powerPlayGoals"],
                        "source": "nhl",
                    }
                )
            for p in stats["goalies"]:
                gl.append(
                    {
                        "playerId": p["playerId"],
                        **keys,
                        "toi": mmss(p["toi"]),
                        "sa": p["shotsAgainst"],
                        "ga": p["goalsAgainst"],
                        "source": "nhl",
                    }
                )
    sk, gl = pd.DataFrame(sk), pd.DataFrame(gl)
    sk = sk[(sk.all_toi > 0) & sk.position.isin(list("CLRD"))]
    gl = gl[gl.toi > 0]
    out = []
    for df in (sk, gl):
        df = df.assign(date=pd.to_datetime(df.date))
        out.append(
            df[df.season >= FIRST_SEASON]
            .astype({"season": "int16", "game_type": "int8"})
            .reset_index(drop=True)
        )
    return out[0], out[1]


TM_SIT = {
    "iceTime": "toi",
    "goalsFor": "gf",
    "goalsAgainst": "ga",
    "xGoalsFor": "xgf",
    "xGoalsAgainst": "xga",
    "shotsOnGoalFor": "sf",
    "shotsOnGoalAgainst": "sa",
    "unblockedShotAttemptsFor": "ff",
    "unblockedShotAttemptsAgainst": "fa",
    "highDangerShotsFor": "hdf",
    "highDangerShotsAgainst": "hda",
}
TM_ALL = {
    "penaltiesFor": "pen_for",
    "penaltiesAgainst": "pen_against",
    "xGoalsPercentage": "xg_pct",
}


def team_game() -> pd.DataFrame:
    raw = pd.read_csv(RAW / "mp" / "all_teams.csv.gz")
    raw = raw[raw.season >= FIRST_SEASON].drop_duplicates(
        ["team", "gameId", "situation"]
    )
    keys = mp_keys(raw.reset_index(drop=True), "team")
    raw = pd.concat(
        [raw.reset_index(drop=True)[["situation"] + list(TM_SIT) + list(TM_ALL)], keys],
        axis=1,
    )
    k = ["gameId", "season", "game_type", "date", "team", "opp", "home"]
    return (
        pivot_situations(raw, k, TM_SIT, TM_ALL)
        .sort_values(["date", "gameId", "team"])
        .reset_index(drop=True)
    )


GL = {
    "icetime": "toi",
    "ongoal": "sa",
    "goals": "ga",
    "xGoals": "xga",
    "unblocked_shot_attempts": "fa",
    "highDangerShots": "hd_sa",
    "highDangerxGoals": "hd_xga",
    "highDangerGoals": "hd_ga",
}


def goalie_game() -> pd.DataFrame:
    base = [
        "playerId",
        "season",
        "gameId",
        "playerTeam",
        "opposingTeam",
        "home_or_away",
        "gameDate",
        "situation",
    ]
    dirs = [RAW / "mp" / "gameByGame" / d for d in ("goalies", "goalies_playoffs")]
    raw = pd.concat(
        [read_gz_dir(d, base + list(GL)) for d in dirs if d.exists()], ignore_index=True
    )
    raw = (
        raw[raw.situation == "all"]
        .drop_duplicates(["playerId", "gameId"])
        .reset_index(drop=True)
    )
    g = pd.concat(
        [
            raw[["playerId"]],
            mp_keys(raw, "playerTeam"),
            raw[list(GL)].rename(columns=GL),
        ],
        axis=1,
    )
    g["gsax"] = g.xga - g.ga
    g["source"] = "mp"
    box = boxscores()[1]
    box = box[
        ~box.set_index(["playerId", "gameId"]).index.isin(
            g.set_index(["playerId", "gameId"]).index
        )
    ]
    g = pd.concat([g, box], ignore_index=True)  # boxscore rows have no xG, so no gsax
    # no starter flag in MoneyPuck: the goalie with the most icetime for that team-game
    g["starter"] = (
        g.groupby(["gameId", "team"]).toi.rank(ascending=False, method="first").eq(1)
    )
    return g.sort_values(["playerId", "date"]).reset_index(drop=True)


def player_static() -> pd.DataFrame:
    rows = []
    for f in sorted((RAW / "nhl" / "bios").glob("*.json")):
        season = int(f.stem.split("_")[1][:4])
        for r in json.loads(f.read_text())["data"]:
            rows.append({**r, "season": season})
    b = (
        pd.DataFrame(rows)
        .sort_values("season")
        .drop_duplicates("playerId", keep="last")
    )  # latest season's bio
    b["name"] = (
        b.skaterFullName.fillna(b.goalieFullName)
        if "goalieFullName" in b
        else b.skaterFullName
    )
    nhl = pd.DataFrame(
        {
            "playerId": b.playerId,
            "name": b.name,
            "birth_date": pd.to_datetime(b.birthDate),
            "height_in": b.height,
            "weight_lb": b.weight,
            "shoots": b.shootsCatches,
            "position": b.positionCode,
            "nationality": b.nationalityCode,
            "draft_year": b.draftYear,
            "draft_round": b.draftRound,
            "draft_overall": b.draftOverall,
            "source": "nhl",
        }
    )
    # MoneyPuck lookup fills players missing from NHL bios
    mp = pd.read_csv(RAW / "mp" / "allPlayersLookup.csv")
    mp = mp[~mp.playerId.isin(nhl.playerId)]
    ft_in = mp.height.str.extract(r"(\d+)' (\d+)").astype(float)
    mp = pd.DataFrame(
        {
            "playerId": mp.playerId,
            "name": mp.name,
            "birth_date": pd.to_datetime(mp.birthDate, errors="coerce"),
            "height_in": ft_in[0] * 12 + ft_in[1],
            "weight_lb": mp.weight,
            "shoots": mp.shootsCatches,
            "position": mp.primaryPosition,
            "nationality": mp.nationality,
            "source": "mp",
        }
    )
    return (
        pd.concat([nhl, mp], ignore_index=True)
        .sort_values("playerId")
        .reset_index(drop=True)
    )


def pool(sched: pd.DataFrame, pg: pd.DataFrame, static: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for f in sorted((RAW / "hch" / "history").glob("*.json")):
        if f.stat().st_size == 0:
            continue
        for lst in json.loads(f.read_text())["playerLists"]:
            for p in lst["players"]:
                rows.append(
                    {
                        "date": f.stem,
                        "tier": lst["id"],
                        "playerId": p["nhlPlayerId"],
                        "name": p["fullName"],
                        "hch_team": p["team"],
                        "hch_scored": p["scored"],
                        "note": p["note"] or "",
                        "times": "|".join(p["availableTimes"]),
                    }
                )
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df.date)
    df["hch_team"] = team(
        df.hch_team.replace("", None)
    )  # blank for some players on 2022-10-13
    df["n_times"] = df.times.str.count(r"\|") + 1
    df["dnp_note"] = df.note.str.contains("Did not play", case=False)

    # HCH sometimes gives a wrong id (0, negative, or stale). For an id we don't know, take the player with the same
    # last name who played that day for the HCH team, or against it (HCH team is the home team for everyone in early 2022)
    df["hch_playerId"] = df.playerId
    last = lambda s: s.str.lower().str.split().str[-1]
    who = pg[["playerId", "date", "team", "opp"]].merge(
        static[["playerId", "name"]], on="playerId"
    )
    who["ln"] = last(who.name)
    bad = (
        df[~df.playerId.isin(static.playerId)]
        .reset_index()
        .assign(ln=lambda d: last(d.name))
    )
    m = pd.concat(
        [
            bad.merge(
                who,
                left_on=["date", "ln", "hch_team"],
                right_on=["date", "ln", c],
                suffixes=("", "_pg"),
            )
            for c in ("team", "opp")
        ]
    ).drop_duplicates(["index", "playerId_pg"])
    m = m[~m.duplicated("index", keep=False)]  # unique matches only
    df.loc[m["index"], "playerId"] = m.playerId_pg.to_numpy()
    # HCH can list the same player twice in a day under two ids: keep one row (HCH's correct id) with all the times
    dup = df.playerId.isin(static.playerId) & df.duplicated(
        ["date", "playerId"], keep=False
    )
    times = (
        df[dup]
        .groupby(["date", "playerId"])
        .times.agg(lambda t: "|".join(dict.fromkeys("|".join(t).split("|"))))
    )
    keep = (
        df[dup]
        .assign(fixed=df.playerId.ne(df.hch_playerId))
        .sort_values("fixed")
        .drop_duplicates(["date", "playerId"])
    )
    keep = keep.drop(columns=["times", "fixed"]).merge(
        times.reset_index(), on=["date", "playerId"]
    )
    df = pd.concat([df[~dup], keep], ignore_index=True)
    df["n_times"] = df.times.str.count(r"\|") + 1

    # game, in order of trust:
    # 1. the player's actual game in MoneyPuck (handles trades and HCH's wrong team field in 2021-22)
    # 2. the team of his most recent earlier game, if that team plays today (scratched players)
    # 3. HCH team on the schedule
    played = pg[["playerId", "date", "gameId", "team", "opp", "home", "all_goals"]]
    df = df.merge(played, on=["playerId", "date"], how="left")
    last = (
        pd.merge_asof(
            df[["playerId", "date"]].reset_index().sort_values("date"),
            pg[["playerId", "date", "team"]]
            .sort_values("date")
            .rename(columns={"team": "last_team"}),
            on="date",
            by="playerId",
            allow_exact_matches=False,
        )
        .set_index("index")
        .last_team
    )
    long = pd.concat(
        [
            sched.assign(team=sched.home, opp=sched.away, home=True),
            sched.assign(team=sched.away, opp=sched.home, home=False),
        ]
    )[["date", "team", "gameId", "opp", "home"]]
    for guess in (last, df.hch_team):
        g = pd.DataFrame({"date": df.date, "team": guess}).merge(
            long, on=["date", "team"], how="left"
        )
        need = df.gameId.isna() & g.gameId.notna().to_numpy()
        for c in ("gameId", "team", "opp", "home"):
            df.loc[need, c] = g.loc[need.to_numpy(), c].to_numpy()
    df = df.merge(sched[["gameId", "game_type", "start_et"]], on="gameId", how="left")

    df["played"] = df.all_goals.notna()
    df["goals"] = df.pop("all_goals")
    df["scored"] = df.goals.gt(0).where(
        df.played
    )  # NaN where no MoneyPuck row (DNP, or playoffs not cached)
    df["team_mismatch"] = df.hch_team.ne(df.team)
    df["no_game"] = (
        df.gameId.isna()
    )  # game postponed after the pool was set (mostly COVID, 2021-22)
    # season from gameId (2024020501 -> 2024), else from the pool date (season starts in fall)
    df["season"] = (
        (df.gameId // 1_000_000)
        .fillna(df.date.dt.year - (df.date.dt.month < 7))
        .astype("int16")
    )
    return df.sort_values(["date", "tier", "playerId"]).reset_index(drop=True)


def git_commit() -> str | None:
    """Short hash of HEAD, with '-dirty' if there are uncommitted changes. None outside git."""
    try:
        run = lambda *c: subprocess.run(["git", *c], cwd=ROOT.parent, capture_output=True, text=True, check=True).stdout.strip()
        return run("rev-parse", "--short", "HEAD") + ("-dirty" if run("status", "--porcelain", "--", "src") else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def summary(t: dict) -> dict:
    """What the build produced and how often HCH's own fields are wrong. Written to data/clean/metadata.json.
    Pass/fail checks are in tests/ (uv run pytest)."""
    s, pg, gg, p = t["schedule"], t["player_game"], t["goalie_game"], t["pool"]
    lab = p[p.played]
    by_date = lab.groupby("date").agg(mp=("scored", "sum"), hch=("hch_scored", "sum"))
    gt = lambda x: {("none" if pd.isna(k) else str(int(k))): int(v) for k, v in x.game_type.value_counts(dropna=False).items()}
    a = (
        pg.assign(y=pg.all_goals > 0)
        .groupby(["split", "game_type"], observed=True)
        .agg(seasons=("season", "nunique"), rows=("y", "size"), rate=("y", "mean"))
    )
    q = (
        p[~p.no_game & p.played]
        .groupby(["split", "game_type"], observed=True)
        .agg(pool_rows=("scored", "size"), pool_days=("date", "nunique"), pool_rate=("scored", "mean"))
    )
    splits = a.join(q).round(3).reset_index()
    day = lambda d: d.max().date().isoformat()
    return {
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "data_through": {
            "moneypuck_games": day(t["team_game"].date),
            "hch_pools": day(p.date),
            "schedule_final": day(s.date[s.final]),
        },
        "tables": {name: {"rows": len(df), "cols": df.shape[1]} for name, df in t.items()},
        "boxscore_rows": {"player_game": int(pg.source.eq("nhl").sum()), "goalie_game": int(gg.source.eq("nhl").sum())},
        "pool": {
            "rows_without_game": int(p.gameId.isna().sum()),
            "hch_ids_fixed": int(p.playerId.ne(p.hch_playerId).sum()),
            "played_share": round(float(p.played.mean()), 3),
            "dnp_note_but_played": int((p.dnp_note & p.played).sum()),
            "hch_scored_disagrees": int((lab.hch_scored != lab.scored.astype(bool)).sum()),
            "labeled_rows": len(lab),
            "dates_hch_0_scorers_mp_some": int(((by_date.hch == 0) & (by_date.mp > 0)).sum()),
            "by_game_type": gt(p),
            "unlabeled_by_game_type": gt(p[~p.played]),
        },
        # rate = P(goal); pool columns exclude no_game rows
        "splits": json.loads(splits.astype({"split": str}).to_json(orient="records")),
    }


def report(meta: dict):
    print(f"built {meta['built_at']} from commit {meta['git_commit']}, data through {meta['data_through']}")
    for name, d in meta["tables"].items():
        print(f"{name:14s} ({d['rows']}, {d['cols']})")
    print("rows from NHL boxscores:", meta["boxscore_rows"])
    for k, v in meta["pool"].items():
        print(f"pool {k}: {v}")
    print("\nsplit summary (rate = P(goal), pool rows exclude no_game):")
    print(pd.DataFrame(meta["splits"]).set_index(["split", "game_type"]).to_string())
    print(f"\nwrote {CLEAN / 'metadata.json'}. Now run: uv run pytest")


if __name__ == "__main__":
    CLEAN.mkdir(exist_ok=True)
    sched, pg, static = schedule(), player_game(), player_static()
    tables = {
        "schedule": sched,
        "player_game": pg,
        "team_game": team_game(),
        "goalie_game": goalie_game(),
        "player_static": static,
        "pool": pool(sched, pg, static),
    }
    for name, df in tables.items():
        if "season" in df:
            df["split"] = split(df.season)
        df.to_parquet(CLEAN / f"{name}.parquet", index=False)
    meta = summary(tables)
    (CLEAN / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    report(meta)
