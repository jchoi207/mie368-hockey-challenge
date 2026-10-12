"""Checks on the clean tables in data/clean. Run after `uv run python src/clean.py`:

    uv run pytest

Structure and consistency only. Nothing here looks at goal rates, so running it on val/test is fine.
Known source gaps are listed explicitly below. A new failure after `cache.py refresh` means new bad data (or a new
gap to add here, with a reason).
"""

import numpy as np
import pandas as pd
import pytest

import clean

TABLES = [
    "schedule",
    "player_game",
    "team_game",
    "goalie_game",
    "player_static",
    "pool",
]

# ---------- known gaps in the sources (gameId, team). Each was checked by hand. ----------

# MoneyPuck has no skater or goalie rows for these team-games at all.
NO_ROWS = {(2019020559, "FLA"), (2025020964, "CHI")}
# MoneyPuck is missing 5 NJD skaters in their first 4 games of 2020-21 (13 rows each).
NJD_2021 = {
    (2020020007, "NJD"),
    (2020020023, "NJD"),
    (2020020046, "NJD"),
    (2020020061, "NJD"),
}
# Real short bench: VGK dressed 15 skaters because of the salary cap.
SHORT_BENCH = {(2020020764, "VGK")}
# Skater goals don't add up to team goals: a scorer's row is missing from MoneyPuck.
GOAL_GAPS = (
    NO_ROWS
    | {(2020020023, "NJD")}
    | {
        (2019020684, "NSH"),
        (2020020805, "OTT"),
        (2020020863, "OTT"),
        (2022020939, "BOS"),
        (2023020345, "PIT"),
        (2024020052, "MIN"),
        (2024020720, "PIT"),
        (2024020949, "NYI"),
        (2026020010, "NYR"),
    }
)
# 2019-20 (warmup) games where MoneyPuck lost part of the game: team goals short of the final score and/or skater
# ice time about a period short. 2019020876 (STL-ANA) has only 1 period. 2019030002/16 are bubble round-robin games.
WARMUP_PARTIAL = {
    2019020357,
    2019020414,
    2019020663,
    2019020876,
    2019020897,
    2019030002,
    2019030016,
}
# 2019-20 goalie logged more ice time than the game had.
GOALIE_TOI_ERRORS = {(2019020019, "TOR")}


@pytest.fixture(scope="session")
def t():
    missing = [n for n in TABLES if not (clean.CLEAN / f"{n}.parquet").exists()]
    if missing:
        pytest.skip(f"run src/clean.py first, missing {missing}")
    return {n: pd.read_parquet(clean.CLEAN / f"{n}.parquet") for n in TABLES}


def rows(df, mask, cols=None, n=10):
    """Failure message: count and the first few offending rows."""
    bad = df[np.asarray(mask)]
    return f"{len(bad)} rows\n{(bad[cols] if cols else bad).head(n).to_string()}"


def known(df, gaps):
    """Mask of rows whose (gameId, team) is in a set of known gaps."""
    return df.set_index(["gameId", "team"]).index.isin(gaps)


def cutoff(t):
    """Latest date MoneyPuck has. Final games after it just haven't been cached yet."""
    return t["team_game"].date.max()


def team_games(t):
    """Every (gameId, team) of a final game up to the cutoff."""
    s = t["schedule"]
    s = s[s.final & (s.date <= cutoff(t))]
    return pd.concat([s.assign(team=s.home), s.assign(team=s.away)])[
        ["gameId", "team", "game_type", "season"]
    ]


# ---------- keys ----------


@pytest.mark.parametrize(
    "table,key",
    [
        ("schedule", ["gameId"]),
        ("player_game", ["playerId", "gameId"]),
        ("team_game", ["gameId", "team"]),
        ("goalie_game", ["playerId", "gameId"]),
        ("player_static", ["playerId"]),
    ],
)
def test_unique_keys(t, table, key):
    """Each table has one row per key (its grain)."""
    df = t[table]
    assert not df.duplicated(key).any(), rows(df, df.duplicated(key, keep=False), key)


def test_one_game_per_player_per_day(t):
    """A skater plays at most one game per date. As-of features rely on this ("before this date" = "before this game")."""
    pg = t["player_game"]
    d = pg.duplicated(["playerId", "date"], keep=False)
    assert not d.any(), rows(pg, d, ["playerId", "gameId", "date"])


def test_pool_one_row_per_player_per_day(t):
    """One pool row per (date, player) with a valid id. HCH sometimes lists a player twice under two ids;
    clean.pool merges them. Unresolved bad ids (e.g. 0) are excluded here, see test_pool_bad_ids.
    """
    p, st = t["pool"], t["player_static"]
    p = p[p.playerId.isin(st.playerId)]
    d = p.duplicated(["date", "playerId"], keep=False)
    assert not d.any(), rows(p, d, ["date", "tier", "playerId", "hch_playerId", "name"])


# ---------- derived columns ----------


@pytest.mark.parametrize(
    "table", ["schedule", "player_game", "team_game", "goalie_game"]
)
def test_season_and_game_type_from_game_id(t, table):
    """season and game_type agree with the gameId (2024020501 = season 2024, type 02), and type is 2 or 3 only."""
    df = t[table]
    bad = (
        (df.season != df.gameId // 1_000_000)
        | (df.game_type != clean.game_type(df.gameId))
        | ~df.game_type.isin([2, 3])
    )
    assert not bad.any(), rows(df, bad, ["gameId", "season", "game_type"])


@pytest.mark.parametrize(
    "table", ["schedule", "player_game", "team_game", "goalie_game", "pool"]
)
def test_split_matches_season(t, table):
    """Every row has a split, and it is SPLITS[season]. Guards against a season leaking into the wrong split."""
    df = t[table]
    bad = df.split.isna() | (df.split.astype(str) != df.season.map(clean.SPLITS))
    assert not bad.any(), rows(df, bad, ["season", "split"])


# ---------- schedule ----------


def test_schedule_teams(t):
    """Every game has two different, known teams."""
    s = t["schedule"]
    bad = s.home.isna() | s.away.isna() | (s.home == s.away)
    assert not bad.any(), rows(s, bad)


def test_schedule_date_is_start_date(t):
    """date is the Eastern date of the start time."""
    s = t["schedule"]
    bad = s.date != s.start_et.dt.normalize()
    assert not bad.any(), rows(s, bad, ["gameId", "date", "start_et"])


def test_team_plays_once_per_day(t):
    """No team has two games on one date (would mean a postponed game was kept twice)."""
    s = t["schedule"]
    long = pd.concat(
        [
            s[["date", "home"]].set_axis(["date", "team"], axis=1),
            s[["date", "away"]].set_axis(["date", "team"], axis=1),
        ]
    )
    d = long.duplicated(keep=False)
    assert not d.any(), rows(long, d)


def test_no_dead_games(t):
    """Games that never happened (postponed, cancelled, unneeded playoff games) are dropped: past seasons are all
    final, and in the current season nothing before the latest final game is unfinished. Played games are kept
    even when the cached schedule is stale (clean.schedule doesn't depend on the run date).
    """
    s = t["schedule"]
    cur = s.season.max()
    bad = ~s.final & ((s.season < cur) | (s.date < s.date[s.final].max()))
    assert not bad.any(), rows(s, bad)


def test_team_codes(t):
    """All team codes in every table are schedule (NHL triCode) codes, e.g. no MoneyPuck 'L.A' or HCH 'LA'."""
    s = t["schedule"]
    codes = set(s.home) | set(s.away)
    used = (
        set(t["player_game"].team)
        | set(t["player_game"].opp)
        | set(t["team_game"].team)
        | set(t["goalie_game"].team)
        | set(t["pool"].team.dropna())
        | set(t["pool"].hch_team.dropna())
    )
    assert used <= codes, sorted(used - codes)


# ---------- game rows agree with the schedule ----------


@pytest.mark.parametrize("table", ["player_game", "team_game", "goalie_game"])
def test_game_rows_match_schedule(t, table):
    """Each game row's game exists and is final, and its date, team, opponent and home flag match the schedule."""
    df = t[table]
    s = (
        t["schedule"]
        .set_index("gameId")[["date", "home", "away", "final"]]
        .add_suffix("_s")
    )
    m = df.join(s, on="gameId")
    assert m.home_s.notna().all(), rows(m, m.home_s.isna(), ["gameId", "date", "team"])
    bad = (
        ~m.final_s.astype(bool)
        | (m.date != m.date_s)
        | ~((m.team == m.home_s) | (m.team == m.away_s))
        | (m.opp != np.where(m.team == m.home_s, m.away_s, m.home_s))
        | (m.home.astype(bool) != (m.team == m.home_s))
    )
    assert not bad.any(), rows(
        m,
        bad,
        [
            "gameId",
            "date",
            "date_s",
            "team",
            "opp",
            "home",
            "home_s",
            "away_s",
            "final_s",
        ],
    )


# ---------- coverage ----------


def test_every_final_game_has_team_rows(t):
    """Every final game up to the cutoff has a team_game row for both teams."""
    tg = team_games(t).merge(
        t["team_game"][["gameId", "team"]], how="left", indicator=True
    )
    bad = tg._merge != "both"
    assert not bad.any(), rows(tg, bad)


def test_skaters_per_team_game(t):
    """Every final team-game has 16-18 skaters (up to 19 in playoffs, where a lineup change mid-series can show).
    16 is real (short benches). Exceptions are the listed MoneyPuck gaps and VGK's 15-skater cap game.
    """
    n = t["player_game"].groupby(["gameId", "team"]).size().rename("n").reset_index()
    m = team_games(t).merge(n, how="left").fillna({"n": 0})
    bad = ((m.n < 16) | (m.n > np.where(m.game_type == 3, 19, 18))) & ~known(
        m, NO_ROWS | NJD_2021 | SHORT_BENCH
    )
    assert not bad.any(), rows(m, bad)


def test_one_starting_goalie(t):
    """Every final team-game has exactly one starter (most ice time). Playoff gaps in MoneyPuck's goalie files
    (e.g. EDM, 2022 playoffs) are filled from NHL boxscores."""
    gs = (
        t["goalie_game"]
        .groupby(["gameId", "team"])
        .starter.sum()
        .rename("starters")
        .reset_index()
    )
    m = team_games(t).merge(gs, how="left").fillna({"starters": 0})
    bad = (m.starters != 1) & ~known(m, NO_ROWS)
    assert not bad.any(), rows(m, bad)


def test_player_game_is_skaters_who_played(t):
    """player_game holds skaters (C/L/R/D) with ice time. Boxscores also list dressed players who never got on,
    including backup goalies. Those are dropped."""
    pg = t["player_game"]
    bad = ~pg.position.isin(list("CLRD")) | ~(pg.all_toi > 0)
    assert not bad.any(), rows(
        pg, bad, ["playerId", "gameId", "position", "all_toi", "source"]
    )


def test_boxscore_rows_are_playoffs_only(t):
    """Rows filled from NHL boxscores (source 'nhl', no xG) only exist for playoff games."""
    for name in ("player_game", "goalie_game"):
        df = t[name]
        bad = df.source.eq("nhl") & df.game_type.ne(3)
        assert not bad.any(), (
            name + "\n" + rows(df, bad, ["playerId", "gameId", "source"])
        )


# ---------- totals reconcile ----------


def test_team_rows_mirror_opponent(t):
    """Each team row has its opponent's row, and goals, xG and shots for one side equal those against the other."""
    tg = t["team_game"]
    m = tg.merge(
        tg, left_on=["gameId", "opp"], right_on=["gameId", "team"], suffixes=("", "_o")
    )
    assert len(m) == len(tg), "some team rows have no opponent row"
    bad = (
        (m.all_gf != m.all_ga_o)
        | ((m.all_xgf - m.all_xga_o).abs() > 1e-3)
        | (m.all_sf != m.all_sa_o)
    )
    assert not bad.any(), rows(
        m, bad, ["gameId", "team", "all_gf", "all_ga_o", "all_xgf", "all_xga_o"]
    )


def test_team_goals_match_final_score(t):
    """MoneyPuck team goals equal the schedule's final score. In a shootout the winner's score is +1 (MoneyPuck
    excludes shootout goals). Exceptions: listed warmup games where MoneyPuck lost part of the game.
    """
    s = t["schedule"]
    sc = pd.concat(
        [s.assign(team=s.home, sc=s.home_score), s.assign(team=s.away, sc=s.away_score)]
    )[["gameId", "team", "sc"]]
    m = t["team_game"].merge(sc, on=["gameId", "team"])
    tied = (m.all_gf == m.all_ga) & m.game_type.eq(2)
    bad = np.where(
        tied, (m.sc != m.all_gf) & (m.sc != m.all_gf + 1), m.sc != m.all_gf
    ) & ~m.gameId.isin(WARMUP_PARTIAL)
    assert not bad.any(), rows(
        m, bad, ["gameId", "date", "team", "all_gf", "all_ga", "sc"]
    )


def test_skater_goals_sum_to_team_goals(t):
    """Goals of a team's skaters add up to the team's goals. A mismatch means a scorer's row is missing, which
    would mislabel a player. Exceptions are listed in GOAL_GAPS."""
    g = (
        t["player_game"]
        .groupby(["gameId", "team"])
        .all_goals.sum()
        .rename("g")
        .reset_index()
    )
    m = t["team_game"].merge(g, how="left")
    bad = (m.g != m.all_gf) & ~known(m, GOAL_GAPS)
    assert not bad.any(), rows(m, bad, ["gameId", "date", "team", "all_gf", "g"])


def test_skater_toi_is_five_skaters(t):
    """Skater ice time adds up to about 5x the game length (4.5x to 5.5x, allowing for penalties and empty nets).
    Far below means missing skaters or a partial game."""
    toi = (
        t["player_game"]
        .groupby(["gameId", "team"])
        .all_toi.sum()
        .rename("toi")
        .reset_index()
    )
    m = t["team_game"].merge(toi)
    r = m.toi / m.all_toi
    bad = (r < 4.5) | (r > 5.5)
    ok = m.gameId.isin(WARMUP_PARTIAL) | known(m, NJD_2021)
    assert not (bad & ~ok).any(), rows(
        m.assign(r=r), bad & ~ok, ["gameId", "team", "toi", "all_toi", "r"]
    )


def test_goalies_within_team(t):
    """Goalie goals against are at most the team's (less with empty-net goals), and goalie ice time is at most the
    game length plus a minute."""
    g = (
        t["goalie_game"]
        .groupby(["gameId", "team"])
        .agg(ga=("ga", "sum"), toi=("toi", "sum"))
        .reset_index()
    )
    m = t["team_game"].merge(g)
    bad = (m.ga > m.all_ga) | ((m.toi > m.all_toi + 60) & ~known(m, GOALIE_TOI_ERRORS))
    assert not bad.any(), rows(
        m, bad, ["gameId", "team", "all_ga", "ga", "all_toi", "toi"]
    )


@pytest.mark.parametrize(
    "table,stats",
    [
        ("player_game", ["goals", "toi", "ixg", "sog"]),
        ("team_game", ["gf", "toi", "xgf"]),
    ],
)
def test_situations_within_all(t, table, stats):
    """5on5 + 5on4 + 4on5 never exceeds the all-situations total (+0.01 for rounding). Checks the situation pivot."""
    df = t[table]
    for c in stats:
        extra = (
            df[[f"ev_{c}", f"pp_{c}", f"pk_{c}"]].sum(axis=1, min_count=1)
            - df[f"all_{c}"]
        )
        assert not (extra > 0.01).any(), c + "\n" + rows(df, extra > 0.01)


# ---------- ranges ----------


def test_player_game_ranges(t):
    """No negative stats, ice time at most 70 min, at most 5 goals, and goals never exceed shots on goal."""
    pg = t["player_game"]
    num = pg.select_dtypes("number").drop(
        columns=["playerId", "gameId", "season", "game_type", "all_game_score"]
    )
    bad = (
        (num < 0).any(axis=1)
        | (pg.all_toi > 70 * 60)
        | (pg.all_goals > 5)
        | (pg.all_goals > pg.all_sog)
    )
    assert not bad.any(), rows(
        pg, bad, ["playerId", "gameId", "all_toi", "all_goals", "all_sog"]
    )


def test_team_games_full_length(t):
    """Every team-game lasts at least 60 minutes. Exception: STL-ANA 2019020876, where MoneyPuck has only 1 period."""
    tg = t["team_game"]
    bad = (tg.all_toi < 3600 - 1) & ~tg.gameId.isin(WARMUP_PARTIAL)
    assert not bad.any(), rows(tg, bad, ["gameId", "team", "all_toi"])


def test_goalie_ranges(t):
    """Goalie ice time, shots and goals against are non-negative, and goals against never exceed shots against."""
    gg = t["goalie_game"]
    bad = (gg[["toi", "sa", "ga"]] < 0).any(axis=1) | (gg.ga > gg.sa)
    assert not bad.any(), rows(gg, bad, ["playerId", "gameId", "toi", "sa", "ga"])


def test_static_ranges(t):
    """Bios are plausible: height 64-82 in, weight 150-270 lb, born 1955-2009."""
    st = t["player_static"]
    bad = (
        (~st.height_in.between(64, 82) & st.height_in.notna())
        | (~st.weight_lb.between(150, 270) & st.weight_lb.notna())
        | (~st.birth_date.dt.year.between(1955, 2009) & st.birth_date.notna())
    )
    assert not bad.any(), rows(
        st, bad, ["playerId", "name", "height_in", "weight_lb", "birth_date"]
    )


# ---------- nulls ----------


def test_no_nulls_in_moneypuck_rows(t):
    """MoneyPuck rows, team rows and the schedule have no missing values. Only boxscore rows lack xG."""
    for name, df in [
        ("schedule", t["schedule"]),
        ("team_game", t["team_game"]),
        ("player_game", t["player_game"].query("source == 'mp'")),
        ("goalie_game", t["goalie_game"].query("source == 'mp'")),
    ]:
        n = df.isna().sum()
        assert n.sum() == 0, f"{name}: {n[n > 0].to_dict()}"


def test_every_player_has_a_bio(t):
    """Every skater and goalie with a game row has a player_static row with birth date, height, weight and position."""
    st = t["player_static"].set_index("playerId")
    for name in ("player_game", "goalie_game"):
        ids = t[name].playerId.unique()
        missing = set(ids) - set(st.index)
        assert (
            not missing
        ), f"{name}: {len(missing)} ids missing, e.g. {sorted(missing)[:5]}"
        n = st.loc[ids, ["birth_date", "height_in", "weight_lb"]].isna().sum()
        assert n.sum() == 0, f"{name}: {n[n > 0].to_dict()}"
    sk = st.loc[t["player_game"].playerId.unique()]
    assert sk.position.notna().all(), sk[sk.position.isna()]


# ---------- pool ----------


def test_pool_tiers(t):
    """Tier is 1 (stars), 2 (steady scorers) or 3 (depth)."""
    p = t["pool"]
    assert p.tier.isin([1, 2, 3]).all(), p.tier.value_counts()


def test_pool_bad_ids(t):
    """Pool ids we don't know (HCH's 0, negative or stale ids) are resolved by clean.pool where possible. Any left
    must not match a player with the same last name who played that day for the HCH team or its opponent
    (if one did, the resolver missed a real game and the row is wrongly a non-play)."""
    p, st, pg = t["pool"], t["player_static"], t["player_game"]
    bad = p[~p.playerId.isin(st.playerId)].assign(
        ln=lambda d: d.name.str.lower().str.split().str[-1]
    )
    who = pg[["playerId", "date", "team", "opp"]].merge(
        st[["playerId", "name"]], on="playerId"
    )
    who["ln"] = who.name.str.lower().str.split().str[-1]
    m = pd.concat(
        [
            bad.merge(
                who, left_on=["date", "ln", "hch_team"], right_on=["date", "ln", c]
            )
            for c in ("team", "opp")
        ]
    )
    assert m.empty, m[
        ["date", "name_x", "hch_team", "playerId_y", "name_y"]
    ].to_string()


def test_pool_label_from_moneypuck(t):
    """played means a player_game row exists for that (player, game). goals match it, scored is goals > 0, and
    scored is empty when the player didn't play. The label never comes from HCH."""
    m = t["pool"].merge(
        t["player_game"][["playerId", "gameId", "all_goals"]],
        on=["playerId", "gameId"],
        how="left",
        indicator=True,
    )
    assert (m.played == m._merge.eq("both")).all(), rows(
        m, m.played != m._merge.eq("both"), ["date", "playerId", "name", "played"]
    )
    pl = m[m.played]
    assert (pl.goals == pl.all_goals).all()
    assert (pl.scored.astype(float) == (pl.goals > 0).astype(float)).all()
    assert m.scored[~m.played].isna().all()


def test_pool_game_matches_schedule(t):
    """no_game is exactly the rows without a game (postponed after the pool was set), and those never count as
    played. Otherwise the game is on the pool date, the player's team is in it, and home and season match.
    """
    p, s = t["pool"], t["schedule"]
    assert (p.no_game == p.gameId.isna()).all()
    assert not (p.no_game & p.played).any()
    m = p[p.gameId.notna()].merge(
        s[["gameId", "date", "home", "away"]].add_suffix("_s"),
        left_on="gameId",
        right_on="gameId_s",
    )
    bad = (
        (m.date != m.date_s)
        | ~((m.team == m.home_s) | (m.team == m.away_s))
        | (m.home.astype(bool) != (m.team == m.home_s))
        | (m.season != m.gameId // 1_000_000)
    )
    assert not bad.any(), rows(
        m, bad, ["date", "date_s", "name", "team", "home", "home_s", "away_s"]
    )
