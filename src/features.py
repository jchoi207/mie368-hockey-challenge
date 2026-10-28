"""Pre-game features at player x game grain, from clean.py tables. Uses only games strictly before the target game
(or the previous season), so it is safe to join onto the pool.

Names are <stat>_<scope>:
  stat   goal (scored, 0/1), ixg, sog, hd_shots, toi (min), pp_toi (min), pp_toi_share (of TOI), *_per60 (per 60 min TOI)
  scope  szntd (season to date), l<n> (last n games), ewm<h> (EWMA, halflife h games), prev_season
  opp_   prefix for the opposing team's stat before the game (xga, sa)

    import features
    f = features.build(player_game, player_static, team_game)  # same index as player_game
"""

import pandas as pd

KEYS = ["playerId", "season"]
TEAM_KEYS = ["team", "season"]
MIN_GP_PREV = 20  # games needed in the previous regular season to trust its rate

FEATURES = {
    "goal_rate_szntd": "P(goal) this season to date",
    "goals_szntd": "goals scored this season to date",
    "gp_szntd": "games played this season to date",
    "goal_rate_l1": "scored in the last game",
    "ixg_l10": "mean ixG, last 10 games",
    "toi_ewm5": "EWMA of TOI (min), halflife 5 games",
    "pp_toi_l10": "mean PP TOI (min), last 10 games",
    "pp_toi_share_l10": "PP TOI / TOI, last 10 games",
    "sog_l10": "mean shots on goal, last 10 games",
    "hd_shots_l10": "mean high-danger shots, last 10 games",
    "ixg_per60_l10": "ixG per 60 min TOI, last 10 games",
    "sog_per60_l10": "shots on goal per 60 min TOI, last 10 games",
    "goal_rate_prev_season": f"P(goal) last regular season, if >= {MIN_GP_PREV} GP",
    "goals_prev_season": f"goals scored last regular season",
    "days_rest": "days since the player's previous game (not reset at season start)",
    "is_fwd": "position is C, L or R",
    "opp_xga_per60_szntd": "opponent xG against per 60, season to date",
    "opp_xga_per60_l10": "opponent xG against per 60, last 10 games",
    "opp_sa_per60_szntd": "opponent shots against per 60, season to date",
    "opp_sa_per60_l10": "opponent shots against per 60, last 10 games",
    "age": "years at game date",
    "height_in": "height (in)",
    "weight_lb": "weight (lb)",
}


def _lagged(df: pd.DataFrame, col: str, by: list[str] = KEYS):
    """col shifted one game within each `by` group (player-season by default), grouped for rolling.
    df must be sorted by date within the group."""
    return df.groupby(by)[col].shift().groupby([df[k] for k in by])


def szn_to_date(
    df: pd.DataFrame, col: str, how: str = "mean", by: list[str] = KEYS
) -> pd.Series:
    """Expanding mean (or sum) of col over earlier games this season."""
    return _lagged(df, col, by).transform(lambda x: getattr(x.expanding(), how)())


def last_n(
    df: pd.DataFrame, col: str, n: int, how: str = "mean", by: list[str] = KEYS
) -> pd.Series:
    """Mean (or sum) of col over the last n games this season."""
    return _lagged(df, col, by).transform(
        lambda x: getattr(x.rolling(n, min_periods=1), how)()
    )


def ewm(
    df: pd.DataFrame, col: str, halflife: float, by: list[str] = KEYS
) -> pd.Series:
    """EWMA of col over earlier games this season."""
    return _lagged(df, col, by).transform(lambda x: x.ewm(halflife=halflife).mean())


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


def prev_season(
    df: pd.DataFrame, col: str, min_gp: int = MIN_GP_PREV
) -> pd.Series:
    """Previous regular season's per-game mean of col. NaN under min_gp games or with no previous season."""
    reg = df[df.game_type == 2]
    p = reg.groupby(KEYS)[col].agg(["mean", "size"])
    p = p.loc[p["size"] >= min_gp, "mean"].rename("v").reset_index()
    p["season"] += 1
    return df[KEYS].merge(p, how="left")["v"].set_axis(df.index)


def opp_form(tg: pd.DataFrame, pg: pd.DataFrame) -> pd.DataFrame:
    """Opposing team's xGA and SA per 60 before each pg game, from team_game. Index matches pg."""
    d = tg.sort_values(["team", "date", "gameId"])
    x = d[TEAM_KEYS].assign(xga=d.all_xga, sa=d.all_sa, toi=d.all_toi / 60)
    f = d[["gameId", "team"]].copy()
    for stat in ("xga", "sa"):
        f[f"opp_{stat}_per60_szntd"] = 60 * ratio_szn_to_date(x, stat, "toi", TEAM_KEYS)
        f[f"opp_{stat}_per60_l10"] = 60 * ratio_last_n(x, stat, "toi", 10, TEAM_KEYS)
    f = f.rename(columns={"team": "opp"})
    return pg[["gameId", "opp"]].merge(f, how="left", on=["gameId", "opp"]).set_axis(pg.index)


def build(pg: pd.DataFrame, static: pd.DataFrame, tg: pd.DataFrame) -> pd.DataFrame:
    """One row per pg row, one column per FEATURES key. Pass all of pg and tg (warmup included) so early seasons get a prior."""
    d = pg.sort_values(["playerId", "date", "gameId"])
    x = d[KEYS + ["game_type"]].assign(
        goal=(d.all_goals > 0).astype("int8"),
        ixg=d.all_ixg,
        sog=d.all_sog,
        hd_shots=d.all_hd_shots,
        toi=d.all_toi / 60,
        pp_toi=d.pp_toi / 60,
    )
    s = static.set_index("playerId")
    pid = d.playerId

    f = pd.DataFrame(index=d.index)
    f["goal_rate_szntd"] = szn_to_date(x, "goal")
    f["goals_szntd"] = szn_to_date(x, "goal", agg="sum")
    f["gp_szntd"] = x.groupby(KEYS).cumcount()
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
    f["days_rest"] = d.groupby("playerId").date.diff().dt.days  # TODO: offseason skews this
    f = f.join(opp_form(tg, d))
    f["is_fwd"] = d.position.ne("D")
    f["age"] = (d.date - pid.map(s.birth_date)).dt.days / 365.25
    f["height_in"] = pid.map(s.height_in)
    f["weight_lb"] = pid.map(s.weight_lb)
    return f[list(FEATURES)].reindex(pg.index)
