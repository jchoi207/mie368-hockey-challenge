"""One elastic-net logistic regression per HCH tier: P(scores | plays) for a pool player, from features.build.
Tune on val (fit on train), then refit on train + val for the test run. Backtest helpers score daily picks
with Tims points (challenge.POINTS) and streaks. notebooks/model.ipynb walks through it.

uv run python src/model.py   # tune on val, print val metrics (does not touch test)
"""

import pickle
import warnings

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import clean
import features
from challenge import POINTS

TIERS = (1, 2, 3)
X_COLS = [  # same set for all tiers, all from features.FEATURES
    "logit_shrunk_rate", "log_ixg_l10", "pp_toi_l10", "is_fwd", "toi_ewm5",
    "opp_sa_per60_szntd", "sog_l10", "opp_g_gsax_career", "is_rookie",
]
assert set(X_COLS) <= set(features.FEATURES)
OUT = clean.ROOT / "models"
GRID_C = (0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0)
GRID_L1 = (0.1, 0.3, 0.5, 0.7, 0.9)  # 0 is ridge, 1 is lasso


def goal_streak(pgx: pd.DataFrame) -> pd.Series:
    """Games in a row with a goal coming into each row, this season (backtest rule only, not a model feature).
    Scratched rows (dressed False) get the streak after the player's last game."""
    d = pgx.sort_values(["playerId", "date", "gameId"])
    keys = [d.playerId, d.season]
    ok = d.dressed.astype(bool)
    goal = (d.all_goals > 0).astype(float).where(ok)
    p = goal[ok]
    pk = [d.playerId[ok], d.season[ok]]
    lag = p.groupby(pk).shift().fillna(0)
    run = lag.eq(0).groupby(pk).cumsum()
    before = lag.groupby([*pk, run]).cumsum()
    after = ((before + 1) * p).reindex(d.index)  # streak after each played game, NaN on scratches
    out = before.reindex(d.index)
    out[~ok] = after.groupby(keys).ffill()[~ok].fillna(0)
    return out.reindex(pgx.index)


def load() -> pd.DataFrame:
    """All pool rows with a game (no_game dropped), features joined on (playerId, gameId).
    Scratched rows (played False) get as-of features from features.with_scratches (state after his last game,
    `stale` True) and scored 0. They are never fit on, only picked from.
    `midnight`: listed in the 12:00 AM snapshot. HCH refills the lists as games lock, so the rest were only added
    later in the day. The backtest picks from midnight rows (the pool you see when picking before any game)."""
    L = lambda n: pd.read_parquet(clean.CLEAN / f"{n}.parquet")
    pg, static, tg, gg, pool = L("player_game"), L("player_static"), L("team_game"), L("goalie_game"), L("pool")
    pool = pool.assign(home=pool.home.astype(bool))
    pgx = features.with_scratches(pg, pool)
    f = features.build(pgx, static, tg, gg)
    f["goal_streak"] = goal_streak(pgx)
    f[["playerId", "gameId"]] = pgx[["playerId", "gameId"]]

    cols = ["date", "tier", "playerId", "name", "team", "opp", "gameId", "game_type", "split", "played", "scored", "times"]
    p = pool.loc[~pool.no_game, cols].reset_index(drop=True)
    p["scored"] = p.scored.fillna(False).astype("int8")
    p["midnight"] = p.pop("times").str.split("|").apply(lambda t: "12:00 AM" in t)
    out = p.merge(f, how="left", on=["playerId", "gameId"], validate="one_to_one")
    out["stale"] = ~out.played
    return out.astype({"game_type": "int8"})


def model(C: float = 0.1, l1_ratio: float = 0.5):
    """Median impute (NaN at season start or with no previous season), scale, elastic-net logistic regression."""
    return make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        LogisticRegression(solver="saga", C=C, l1_ratio=l1_ratio, max_iter=5000, random_state=0),
    )


def _xy(d: pd.DataFrame):
    return d[X_COLS].astype(float), d.scored


def tune(d: pd.DataFrame, grid_c=GRID_C, grid_l1=GRID_L1) -> pd.DataFrame:
    """Val log loss per (tier, C, l1_ratio), each fit on train played rows."""
    rows = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        for t in TIERS:
            tr = d[(d.split == "train") & (d.tier == t) & d.played]
            va = d[(d.split == "val") & (d.tier == t) & d.played]
            for c in grid_c:
                for l1 in grid_l1:
                    m = model(c, l1).fit(*_xy(tr))
                    p = m.predict_proba(_xy(va)[0])[:, 1]
                    nz = int((coefs(m) != 0).sum())
                    rows.append({"tier": t, "C": c, "l1_ratio": l1, "val_logloss": log_loss(va.scored, p), "nonzero": nz})
    return pd.DataFrame(rows)


def best_params(grid: pd.DataFrame) -> dict:
    b = grid.loc[grid.groupby("tier").val_logloss.idxmin()]
    return {r.tier: {"C": r.C, "l1_ratio": r.l1_ratio} for r in b.itertuples()}


def fit(d: pd.DataFrame, params: dict, splits=("train",)) -> dict:
    """One model per tier on played pool rows of the given splits."""
    tr = d[d.split.isin(splits) & d.played]
    return {t: model(**params[t]).fit(*_xy(tr[tr.tier == t])) for t in TIERS}


def predict(d: pd.DataFrame, models: dict) -> pd.Series:
    p = pd.Series(np.nan, index=d.index)
    for t in TIERS:
        s = d.tier == t
        p[s] = models[t].predict_proba(_xy(d[s])[0])[:, 1]
    return p


def coefs(m) -> pd.Series:
    return pd.Series(m.named_steps["logisticregression"].coef_[0], index=X_COLS)


def metrics(d: pd.DataFrame, p: str, base: dict) -> pd.DataFrame:
    """Per tier and game_type on played rows: log loss vs a constant base rate, Brier, AUC."""
    rows = []
    for (t, gt), g in d[d.played].groupby(["tier", "game_type"]):
        rows.append(
            {
                "tier": t,
                "game_type": gt,
                "rows": len(g),
                "rate": g.scored.mean(),
                "mean_p": g[p].mean(),
                "logloss": log_loss(g.scored, g[p], labels=[0, 1]),
                "logloss_base": log_loss(g.scored, np.full(len(g), base[t]), labels=[0, 1]),
                "brier": brier_score_loss(g.scored, g[p]),
                "auc": roc_auc_score(g.scored, g[p]),
            }
        )
    return pd.DataFrame(rows).set_index(["tier", "game_type"])


def picks(d: pd.DataFrame, score: str, midnight: bool = True) -> pd.DataFrame:
    """Highest `score` per (date, tier) among listed players (scratches included, they count as misses).
    midnight=True picks only from the 12:00 AM snapshot."""
    if midnight:
        d = d[d.midnight]
    return d.loc[d.groupby(["date", "tier"])[score].idxmax()]


def days(pk: pd.DataFrame) -> pd.DataFrame:
    """One row per pool day: hits per tier, total hits, Tims points."""
    h = pk.pivot_table(index="date", columns="tier", values="scored", aggfunc="sum").add_prefix("t")
    h["hits"] = h.sum(axis=1).astype(int)
    h["points"] = h.hits.map(POINTS)
    h["game_type"] = pk.groupby("date").game_type.max()
    return h


def streaks(hit: pd.Series) -> pd.Series:
    """Lengths of runs of consecutive pool days where hit is True (days without a pool don't break a run)."""
    run = (hit != hit.shift()).cumsum()
    return hit.groupby(run).agg(["first", "size"]).query("first")["size"].reset_index(drop=True)


def main():
    d = load()
    grid = tune(d)
    params = best_params(grid)
    models = fit(d, params)
    OUT.mkdir(exist_ok=True)
    with open(OUT / "logreg_tiers.pkl", "wb") as fh:
        pickle.dump({"models": models, "params": params, "features": X_COLS}, fh)

    pd.set_option("display.width", 200, "display.max_columns", 20, "display.precision", 3)
    print("best params:", params)
    print(pd.DataFrame({f"tier{t}": coefs(m) for t, m in models.items()}))
    d["p"] = predict(d, models)
    base = d[(d.split == "train") & d.played].groupby("tier").scored.mean().to_dict()
    print(metrics(d[d.split == "val"], "p", base))


if __name__ == "__main__":
    main()
