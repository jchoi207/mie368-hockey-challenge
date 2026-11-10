"""Pre-game features at player x game grain, from clean.py tables. Uses only games strictly before the target game
(or the previous season), so it is safe to join onto the pool.

Names are <stat>_<scope>:
  stat   goal (scored, 0/1), ixg, sog, hd_shots, toi (min), pp_toi (min), pp_toi_share (of TOI), *_per60 (per 60 min TOI)
  scope  szntd (season to date), l<n> (last n games), ewm<h> (EWMA, halflife h games), prev_season
  opp_   prefix for the opposing team's stat before the game (xga, sa, pen taken)
  own_   prefix for the player's own team's stat before the game (xgf)
  opp_g_ prefix for the opposing starting goalie's stat before the game (gsax per 100 shots), opp_goalie_ for sv % and GAA

    import features
    f = features.build(player_game, player_static, team_game, goalie_game)  # same index as player_game
    # to also cover pool players who sat out: pgx = features.with_scratches(player_game, pool); f = build(pgx, ...)
"""

from functools import cache

import numpy as np
import pandas as pd

import clean

KEYS = ["playerId", "season"]
TEAM_KEYS = ["team", "season"]
MIN_GP_PREV = 20  # games needed in the previous regular season to trust its rate
# NHL rookie rule: <= 25 GP in every prior regular season, not 6+ GP in two prior seasons, under 26 on Sep 15
ROOKIE_MAX_GP, ROOKIE_TWO_SZN_GP, ROOKIE_MAX_AGE = 25, 6, 26
GOALIE_K_CAREER = 1000  # shots of league-average prior added to a goalie's career GSAx (about 35 starts)
GOALIE_K_L10 = 300  # same for the last-10 window (about 10 starts)
SHOOT_K = 100  # shots of league-average prior added to a player's career shooting % (about 40 games)
SHOOT_PRIOR = 0.10  # league goals per shot on goal
SHRUNK_FLOOR = 0.02  # a 0 rate (0 goals last season and this one) still scores ~3%, so floor before the logit
TIER_MAPPING = {1: "Stars", 2: "Steady scorers", 3: "Depth players"}


FEATURES = {
    "goal_rate_szntd": "P(goal) this season to date",
    # "goals_szntd": "goals scored this season to date", essentially the same as goal_rate_szntd, but not normalized by GP
    # "gp_szntd": "games played this season to date",  # pruned: weights the shrinkage inside logit_shrunk_rate, entered late (1 of 3 folds)
    "goal_rate_l1": "scored in the last game",
    # "ixg_l10": "mean ixG, last 10 games",  # pruned: log_ixg_l10 fits better, raw only bent the tails
    "toi_ewm5": "EWMA of TOI (min), halflife 5 games",
    "pp_toi_l10": "mean PP TOI (min), last 10 games",
    # "pp_toi_share_l10": "PP TOI / TOI, last 10 games",  # pruned: Spearman ~1 with pp_toi_l10
    "sog_l10": "mean shots on goal, last 10 games",
    # "hd_shots_l10": "mean high-danger shots, last 10 games",  # pruned: subset of ixG, entered last with ~0 gain
    # "ixg_per60_l10": "ixG per 60 min TOI, last 10 games",  # pruned: log_ixg_l10 + toi_ewm5 cover it, ~0 gain
    # "sog_per60_l10": "shots on goal per 60 min TOI, last 10 games",  # pruned: sog_l10 + toi_ewm5 cover it, never entered
    # "goal_rate_prev_season": f"P(goal) last regular season, if >= {MIN_GP_PREV} GP",  # pruned: the prior inside logit_shrunk_rate, never entered once it was in
    # "goals_prev_season": "P(goal) last regular season, any GP",  # essentially the same as goal_rate_prev_season, but not normalized by GP
    # "days_rest": "days since the player's previous game (not reset at season start)",  # pruned: b2b captures the rest effect, days_rest is skewed by the offseason
    "is_fwd": "position is C, L or R",
    "is_rookie": "NHL rookie this season (prior GP from full MoneyPuck careers, fixed for the season)",
    # "opp_xga_per60_szntd": "opponent xG against per 60, season to date",  # pruned: never entered, opp_sa_per60_szntd and opp_xga_per60_l10 cover it
    "opp_xga_per60_l10": "opponent xG against per 60, last 10 games",
    "opp_sa_per60_szntd": "opponent shots against per 60, season to date",
    # "opp_sa_per60_l10": "opponent shots against per 60, last 10 games",  # pruned: same stat as opp_sa_per60_szntd, never entered
    # "opp_pen_per60_szntd": "opponent penalties taken per 60, season to date",  # pruned: same stat as opp_pen_per60_l10, never entered
    "opp_pen_per60_l10": "opponent penalties taken per 60, last 10 games",
    "own_xgf_per60_szntd": "own team xG for per 60, season to date",
    # "own_xgf_per60_l10": "own team xG for per 60, last 10 games",  # pruned: same stat as own_xgf_per60_szntd, never entered
    "shoot_pct_career": f"goals per shot on goal, career to date, shrunk ({SHOOT_K} shots)",
    "is_home": "home game",
    "opp_g_gsax_career": f"opp starting goalie GSAx per 100 shots, career to date, shrunk ({GOALIE_K_CAREER} shots)",
    # "opp_g_gsax_l10": f"opp starting goalie GSAx per 100 shots, last 10 games, shrunk ({GOALIE_K_L10} shots)",  # pruned: noisier window of opp_g_gsax_career, never entered
    # "opp_goalie_sv_szntd": "opposing starting goalie's save % this season to date (all his games, any team)",  # pruned: Spearman ~-1 with GAA, no shot quality adjustment (GSAx has it), never entered
    # "opp_goalie_gaa_szntd": "opposing starting goalie's goals against per 60 min this season to date",  # pruned: Spearman ~-1 with sv %, no shot quality adjustment (GSAx has it), never entered
    "age": "years at game date",
    "height_in": "height (in)",
    "weight_lb": "weight (lb)",
    # derived: transforms a linear logit can't build itself
    # "shrunk_rate": "goal_rate_szntd shrunk toward goal_rate_prev_season (0.10 if none), worth 20 games",  # logit version fits better
    "logit_shrunk_rate": f"logit of shrunk_rate (goal_rate_szntd shrunk toward goal_rate_prev_season, 20 games), floored at {SHRUNK_FLOOR}",
    "log_ixg_l10": "log(ixg_l10 + 0.01), so logit(P) is linear in log expected goals",
    "b2b": "second game of a back-to-back (days_rest == 1)",
    "is_playoff": "playoff game",
}

# Feature themes, the unit of feature selection. Every FEATURES key is in exactly one.
GROUPS = {
    "scoring history": ["goal_rate_szntd", "goal_rate_l1", "logit_shrunk_rate"],
    "shot generation": ["sog_l10", "log_ixg_l10"],
    "finishing": ["shoot_pct_career"],
    "usage": ["toi_ewm5", "pp_toi_l10"],
    "opp defence": ["opp_xga_per60_l10", "opp_sa_per60_szntd", "opp_pen_per60_l10"],
    "opp goalie": ["opp_g_gsax_career"],
    "own team": ["own_xgf_per60_szntd"],
    "context": ["is_home", "b2b", "is_playoff"],
    "profile": ["is_fwd", "is_rookie", "age", "height_in", "weight_lb"],
}
THEME = {c: g for g, cols in GROUPS.items() for c in cols}  # feature -> theme
assert sorted(THEME) == sorted(FEATURES) and len(THEME) == sum(map(len, GROUPS.values()))


def _dressed(df: pd.DataFrame) -> pd.Series:
    """True for rows the player actually played. Frames without a `dressed` column are all played."""
    return (
        df["dressed"].astype(bool)
        if "dressed" in df
        else pd.Series(True, index=df.index)
    )


def _asof(df: pd.DataFrame, col: str, fn, by: list[str] = KEYS) -> pd.Series:
    """fn(col) over the games played so far in each `by` group, as of just before each row. Rows the player sat out
    (`dressed` False) get the state after his last game played, and add nothing to later windows.
    df must be sorted by date within the group and have a unique index."""
    ok = _dressed(df)
    keys = lambda d: [d[k] for k in by]
    played = df[ok]
    post = (
        played[col].groupby(keys(played)).transform(fn).reindex(df.index)
    )  # state after each played game
    pos = pd.Series(np.where(ok, np.arange(len(df)), np.nan), index=df.index)
    src = (
        pos.groupby(keys(df)).ffill().groupby(keys(df)).shift().to_numpy()
    )  # row of the last game played before this one
    vals = post.to_numpy()
    return pd.Series(
        np.where(np.isnan(src), np.nan, vals[np.nan_to_num(src).astype(int)]),
        index=df.index,
    )


def szn_to_date(
    df: pd.DataFrame, col: str, how: str = "mean", by: list[str] = KEYS
) -> pd.Series:
    """Expanding mean (or sum) of col over earlier games this season."""
    return _asof(df, col, lambda x: getattr(x.expanding(), how)(), by)


def last_n(
    df: pd.DataFrame, col: str, n: int, how: str = "mean", by: list[str] = KEYS
) -> pd.Series:
    """Mean (or sum) of col over the last n games this season."""
    return _asof(df, col, lambda x: getattr(x.rolling(n, min_periods=1), how)(), by)


def ewm(df: pd.DataFrame, col: str, halflife: float, by: list[str] = KEYS) -> pd.Series:
    """EWMA of col over earlier games this season."""
    return _asof(df, col, lambda x: x.ewm(halflife=halflife).mean(), by)


def ratio_last_n(
    df: pd.DataFrame, num: str, den: str, n: int, by: list[str] = KEYS
) -> pd.Series:
    """sum(num) / sum(den) over the last n games. Weights games by den, unlike a mean of per-game ratios."""
    return last_n(df, num, n, "sum", by) / last_n(df, den, n, "sum", by)


def ratio_szn_to_date(
    df: pd.DataFrame, num: str, den: str, by: list[str] = KEYS
) -> pd.Series:
    """sum(num) / sum(den) over earlier games this season."""
    return szn_to_date(df, num, "sum", by) / szn_to_date(df, den, "sum", by)


def prev_season(df: pd.DataFrame, col: str, min_gp: int = MIN_GP_PREV) -> pd.Series:
    """Previous regular season's per-game mean of col. NaN under min_gp games or with no previous season."""
    reg = df[(df.game_type == 2) & _dressed(df)]
    p = reg.groupby(KEYS)[col].agg(["mean", "size"])
    p = p.loc[p["size"] >= min_gp, "mean"].rename("v").reset_index()
    p["season"] += 1
    return df[KEYS].merge(p, how="left")["v"].set_axis(df.index)


def shrunk_rate(f: pd.DataFrame, k: int = 20, prior: float = 0.10) -> pd.Series:
    """Season-to-date goal rate shrunk toward last season's rate (`prior` if none), worth k games. Takes build() output."""
    return (
        f.goal_rate_szntd.fillna(0) * f.gp_szntd
        + k * f.goal_rate_prev_season.fillna(prior)
    ) / (f.gp_szntd + k)


@cache
def career_gp() -> pd.DataFrame:
    """Regular-season GP by playerId (rows) x season (columns), full MoneyPuck careers (back to 2008-09).
    player_game starts in 2019-20, too late for the rookie rule."""
    out = []
    for f in sorted((clean.RAW / "mp" / "gameByGame" / "skaters").glob("*.csv.gz")):
        if f.stat().st_size == 0:
            continue
        df = pd.read_csv(f, usecols=["playerId", "season", "gameId", "situation"])
        out.append(df[(df.situation == "all") & (clean.game_type(df.gameId) == 2)])
    d = pd.concat(out).drop_duplicates(["playerId", "gameId"])
    return d.groupby(["playerId", "season"]).size().unstack(fill_value=0)


def is_rookie(df: pd.DataFrame, static: pd.DataFrame, gp: pd.DataFrame) -> pd.Series:
    """NHL rookie status for each df row's (playerId, season), from GP in seasons before it. Unknown birth date counts as young."""
    out = []
    bd = static.set_index("playerId").birth_date
    for season in df.season.unique():
        ids = pd.Index(df.loc[df.season == season, "playerId"].unique())
        prior = gp.loc[:, gp.columns < season].reindex(ids, fill_value=0)
        age = (pd.Timestamp(f"{season}-09-15") - ids.map(bd).to_series(index=ids)).dt.days / 365.25
        ok = (
            (prior.max(axis=1) <= ROOKIE_MAX_GP)
            & ((prior >= ROOKIE_TWO_SZN_GP).sum(axis=1) < 2)
            & ~(age >= ROOKIE_MAX_AGE)
        )
        out.append(pd.DataFrame({"playerId": ids, "season": season, "v": ok.to_numpy()}))
    r = pd.concat(out)
    return df[KEYS].merge(r, how="left", on=KEYS)["v"].set_axis(df.index)


def team_form(
    tg: pd.DataFrame, pg: pd.DataFrame, side: str, **stats: str
) -> pd.DataFrame:
    """A team's per-60 stats (season to date, last 10) before each pg game, from team_game. side is "opp" (the
    opposing team) or "own" (the player's team). stats maps a feature stem to a team_game column. Index matches pg."""
    d = tg.sort_values(["team", "date", "gameId"])
    x = d[TEAM_KEYS].assign(
        toi=d.all_toi / 60, **{k: d[v] for k, v in stats.items()}
    )
    f = d[["gameId", "team"]].copy()
    for stat in stats:
        f[f"{side}_{stat}_per60_szntd"] = 60 * ratio_szn_to_date(x, stat, "toi", TEAM_KEYS)
        f[f"{side}_{stat}_per60_l10"] = 60 * ratio_last_n(x, stat, "toi", 10, TEAM_KEYS)
    key = "opp" if side == "opp" else "team"
    f = f.rename(columns={"team": key})
    return (
        pg[["gameId", key]]
        .merge(f, how="left", on=["gameId", key])
        .set_axis(pg.index)
        .drop(columns=["gameId", key])
    )


def opp_form(tg: pd.DataFrame, pg: pd.DataFrame) -> pd.DataFrame:
    """Opposing team's xGA, SA and penalties taken per 60 before each pg game. Index matches pg."""
    return team_form(tg, pg, "opp", xga="all_xga", sa="all_sa", pen="all_pen_for")


def own_form(tg: pd.DataFrame, pg: pd.DataFrame) -> pd.DataFrame:
    """The player's own team's xGF per 60 before each pg game. Index matches pg."""
    return team_form(tg, pg, "own", xgf="all_xgf")


def opp_goalie(gg: pd.DataFrame, pg: pd.DataFrame) -> pd.DataFrame:
    """Opposing starting goalie's stats before each pg game: GSAx per 100 shots faced, shrunk toward 0 (league average),
    career to date (not reset each season, goalies need the shots) and last 10 games; save % and GAA season to date.
    The starter is the actual one (most ice time), which is post-game info, so this is optimistic by the share of games
    where it wasn't known.
    """
    d = gg.sort_values(["playerId", "date", "gameId"])
    ok = d.gsax.notna()  # 16 playoff rows from boxscores have no xG
    x = pd.DataFrame(
        {
            "playerId": d.playerId,
            "season": 0,
            "gsax": d.gsax.where(ok, 0),
            "sa": d.sa.where(ok, 0),
        }
    )
    f = d[["gameId", "team", "starter"]].copy()
    career = {
        c: _asof(x, c, lambda s: s.expanding().sum(), ["playerId"])
        for c in ("gsax", "sa")
    }
    last10 = {c: last_n(x, c, 10, "sum", ["playerId"]) for c in ("gsax", "sa")}
    f["opp_g_gsax_career"] = (
        100 * career["gsax"] / (career["sa"].fillna(0) + GOALIE_K_CAREER)
    )
    f["opp_g_gsax_l10"] = 100 * last10["gsax"] / (last10["sa"].fillna(0) + GOALIE_K_L10)
    y = d[["playerId", "season", "ga", "sa"]].assign(toi_min=d.toi / 60)
    f["opp_goalie_sv_szntd"] = 1 - ratio_szn_to_date(y, "ga", "sa")
    f["opp_goalie_gaa_szntd"] = 60 * ratio_szn_to_date(y, "ga", "toi_min")
    f = f[f.starter].rename(columns={"team": "opp"}).drop(columns="starter")
    m = (
        pg[["gameId", "opp"]]
        .merge(f, how="left", on=["gameId", "opp"])
        .set_axis(pg.index)
    )
    return m.drop(columns=["gameId", "opp"])


def with_scratches(pg: pd.DataFrame, pool: pd.DataFrame) -> pd.DataFrame:
    """pg plus one stat-less row per pool row whose game the player sat out (scheduled game, not played). `dressed`
    marks real rows. Pass the result to build() so the scratches get as-of features. pg's index is kept, new rows are
    appended, so build(...).reindex(pg.index) gives the same rows as before."""
    cols = [
        "playerId",
        "gameId",
        "season",
        "split",
        "game_type",
        "team",
        "opp",
        "home",
        "date",
    ]
    s = pool.loc[~pool.no_game & ~pool.played, cols].astype(
        {c: pg[c].dtype for c in cols if c in pg}
    )
    s.index = pd.RangeIndex(pg.index.max() + 1, pg.index.max() + 1 + len(s))
    return pd.concat([pg.assign(dressed=True), s.assign(dressed=False)])


def build(
    pg: pd.DataFrame,
    static: pd.DataFrame,
    tg: pd.DataFrame,
    gg: pd.DataFrame,
    gp: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """One row per pg row, one column per FEATURES key. Pass all of pg, tg and gg (warmup included) so early seasons get a prior.
    gp is career_gp(), read from the raw logs if not given."""
    d = pg.sort_values(["playerId", "date", "gameId"])
    x = d[KEYS + ["game_type"]].assign(
        dressed=_dressed(d),
        goal=(d.all_goals > 0).astype("int8"),
        ixg=d.all_ixg,
        sog=d.all_sog,
        hd_shots=d.all_hd_shots,
        toi=d.all_toi / 60,
        pp_toi=d.pp_toi / 60,
        goals=d.all_goals,
    )
    s = static.set_index("playerId")
    pid = d.playerId

    f = pd.DataFrame(index=d.index)
    f["goal_rate_szntd"] = szn_to_date(x, "goal")
    f["goals_szntd"] = szn_to_date(x, "goal", how="sum")
    f["gp_szntd"] = szn_to_date(x.assign(n=1), "n", "sum").fillna(0).astype("int16")
    f["goal_rate_l1"] = last_n(x, "goal", 1)
    f["ixg_l10"] = last_n(x, "ixg", 10)
    f["toi_ewm5"] = ewm(x, "toi", halflife=5)
    f["pp_toi_l10"] = last_n(x, "pp_toi", 10)
    f["pp_toi_share_l10"] = ratio_last_n(x, "pp_toi", "toi", 10)
    f["sog_l10"] = last_n(x, "sog", 10)
    f["hd_shots_l10"] = last_n(x, "hd_shots", 10)
    f["ixg_per60_l10"] = 60 * ratio_last_n(x, "ixg", "toi", 10)
    f["sog_per60_l10"] = 60 * ratio_last_n(x, "sog", "toi", 10)
    f["goal_rate_prev_season"] = prev_season(x, "goal")
    f["goals_prev_season"] = prev_season(x, "goal", min_gp=1)  # TODO: maybe use min_gp for this too
    x["day"] = (d.date - pd.Timestamp("2000-01-01")).dt.days
    f["days_rest"] = x.day - _asof(
        x, "day", lambda v: v, ["playerId"]
    )  # TODO: offseason skews this
    career = {
        c: _asof(x, c, lambda v: v.expanding().sum(), ["playerId"])
        for c in ("goals", "sog")
    }  # career, not reset each season
    f["shoot_pct_career"] = (career["goals"].fillna(0) + SHOOT_K * SHOOT_PRIOR) / (
        career["sog"].fillna(0) + SHOOT_K
    )
    f["is_home"] = d.home.astype(bool)
    f = f.join(opp_form(tg, d)).join(own_form(tg, d)).join(opp_goalie(gg, d))
    f["is_fwd"] = d.position.fillna(pid.map(s.position)).ne("D")
    f["is_rookie"] = is_rookie(d, static, career_gp() if gp is None else gp)
    f["age"] = (d.date - pid.map(s.birth_date)).dt.days / 365.25
    f["height_in"] = pid.map(s.height_in)
    f["weight_lb"] = pid.map(s.weight_lb)
    f["shrunk_rate"] = shrunk_rate(f)
    p = f.shrunk_rate.clip(SHRUNK_FLOOR, 1 - SHRUNK_FLOOR)
    f["logit_shrunk_rate"] = np.log(p / (1 - p))
    f["log_ixg_l10"] = np.log(f.ixg_l10 + 0.01)
    f["b2b"] = f.days_rest.eq(1)
    f["is_playoff"] = d.game_type.eq(3)
    return f[list(FEATURES)].reindex(pg.index)
