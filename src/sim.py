"""Simulated Hockey Challenge leaderboard: a field of bots against our picks on real pool days and outcomes.
Used by notebooks/simulation.ipynb (validation), test.ipynb and figures.ipynb.

Each bot has an archetype (what it ranks players by) and a noise level: the probability it takes its archetype's
top-ranked player. It walks down its ranking and takes the k-th ranked player with probability proportional to
q^(k-1), q = 1 - level, so the noise means the same thing for every archetype whatever the scale of its score.
Tied players share their ranks' probability evenly (random bots: every player tied, so a uniform pick).

Leaderboard order follows the rules: correct picks, then 3/3 days, then 2/2 days, then a random draw.
"""

import numpy as np
import pandas as pd

import clean
import model as M

MIX = {"crowd": 0.30, "random": 0.25, "streak": 0.20, "shrunk": 0.15, "model": 0.10}  # share of bots
LEVELS = (0.85, 0.75, 0.65, 0.55, 0.45, 0.35, 0.25)  # P(bot takes its top-ranked player), spread evenly over bots
SCORE = {"crowd": "g82", "streak": "streak_s", "shrunk": "logit_shrunk_rate", "model": "p", "random": None}
N_MAX, B, TARGET_Q, SWAP_OWN, SEED = 1_000_000, 1000, 0.99, 0.40, 368
POP = np.array([0, 1, 1, 2, 1, 2, 2, 3], np.uint8)  # correct picks from a 3-bit mask (bit t-1 = pool t scored)
TIMS = np.array([0, 10, 25, 100], np.int16)  # daily Tims Rewards points by correct picks


def goals_82() -> pd.DataFrame:
    """Each player's goals over his last 82 games, per game row (the crowd's score)."""
    pg = pd.read_parquet(clean.CLEAN / "player_game.parquet", columns=["playerId", "date", "gameId", "all_goals"])
    pg = pg.sort_values(["playerId", "date", "gameId"])
    pg["g82"] = pg.groupby("playerId").all_goals.transform(lambda s: s.rolling(82, min_periods=1).sum())
    return pg[["date", "playerId", "g82"]]


def pool_rows(rows: pd.DataFrame, g82: pd.DataFrame) -> pd.DataFrame:
    """12:00 AM pool rows (column `p` = model P) with the crowd and streak scores, as of the day before."""
    x = pd.merge_asof(rows.sort_values("date"), g82.sort_values("date"), on="date", by="playerId",
                      allow_exact_matches=False).reset_index(drop=True)
    x["g82"] = x.g82.fillna(0)
    x["streak_s"] = x.goal_streak.fillna(0) + x.g82 / 1000  # streak, ties broken by goals
    return x


def weights(v: pd.DataFrame) -> dict:
    """{(archetype, level index): pick probability per row of v}, summing to 1 within each (date, tier)."""
    grp = [v.date, v.tier]
    out = {}
    for a, col in SCORE.items():
        s = pd.Series(0.0, index=v.index) if col is None else v[col].fillna(-np.inf)
        pos = s.groupby(grp).rank(ascending=False, method="first") - 1  # 0 = top-ranked
        for k, lev in enumerate(LEVELS):
            w = (1 - lev) ** pos
            w = w.groupby([v.date, v.tier, s]).transform("mean")  # tied players share their ranks' weight
            out[a, k] = (w / w.groupby(grp).transform("sum")).to_numpy()
    return out


def simulate(v: pd.DataFrame, W: dict, n: int = N_MAX, seed: int = SEED):
    """bits (days, n): bit t-1 set if the bot's pool-t pick scored; arch, lev (index into LEVELS) per bot;
    own per row of v: share of bots picking that player."""
    dates = np.sort(v.date.unique())
    r = np.random.default_rng(seed)
    arch = r.choice(list(MIX), n, p=list(MIX.values()))
    lev = r.integers(0, len(LEVELS), n)
    cells = [(a, k, np.flatnonzero((arch == a) & (lev == k))) for a in MIX for k in range(len(LEVELS))]
    bits, own = np.zeros((len(dates), n), np.uint8), np.zeros(len(v))
    day = {dt: i for i, dt in enumerate(dates)}
    for (dt, t), g in v.groupby(["date", "tier"]):
        ix, y = g.index.to_numpy(), g.scored.to_numpy().astype(np.uint8)
        for a, k, idx in cells:
            cw = np.cumsum(W[a, k][ix])
            pick = np.minimum(np.searchsorted(cw / cw[-1], r.random(len(idx))), len(g) - 1)
            bits[day[dt], idx] |= y[pick] << np.uint8(t - 1)
            own[ix] += np.bincount(pick, minlength=len(g))
    return bits, arch, lev, own / n


def expected(v: pd.DataFrame, W: dict, col: str = "scored", rows=None) -> pd.DataFrame:
    """Expected season total of `col` (scored: realised outcomes; p: model P) per archetype x level."""
    m = np.ones(len(v), bool) if rows is None else np.asarray(rows)
    x = v[col].to_numpy(float)
    return pd.DataFrame({LEVELS[k]: {a: (W[a, k] * x)[m].sum() for a in MIX} for k in range(len(LEVELS))})


def bits_of(pk: pd.DataFrame, dates) -> np.ndarray:
    """Per-day bit mask (days,) from a picks table (one row per date and tier)."""
    m = pk.scored.to_numpy().astype(np.uint8) << (pk.tier.to_numpy() - 1).astype(np.uint8)
    return pd.Series(m).groupby(pk.date.to_numpy()).sum().reindex(dates).to_numpy().astype(np.uint8)


def key(h):
    """Leaderboard key from correct picks per day. Summed over <= 255 days it orders exactly like the rules."""
    h = np.asarray(h, dtype=np.int64)
    return h * 65536 + (h == 3) * 256 + (h == 2)


def key_sum(h) -> np.ndarray:
    return h.sum(0, dtype=np.int64) * 65536 + (h == 3).sum(0) * 256 + (h == 2).sum(0)


def rank_vs(our_key, bot_keys) -> float:
    """Expected rank among bot_keys (exact ties split randomly)."""
    return 1 + (bot_keys > our_key).sum() + 0.5 * (bot_keys == our_key).sum()


def strategy_picks(v: pd.DataFrame) -> dict:
    """Our leaderboard strategies' picks. v needs `own`."""
    fade = lambda lam: M.picks(v.assign(s=np.log(v.p) + lam * np.log1p(-v.own)), "s", midnight=False)
    r1 = v.groupby(["date", "tier"]).p.rank(ascending=False, method="first")
    top, second = (v[(v.tier == 1) & (r1 == k)].set_index("date") for k in (1, 2))
    swap = top.where(top.own <= SWAP_OWN, second).reset_index()
    return {"model": M.picks(v, "p", midnight=False), **{f"fade {lam}": fade(lam) for lam in (0.25, 0.5, 1)},
            "tier-1 swap": pd.concat([swap, M.picks(v[v.tier > 1], "p", midnight=False)])}


def leaderboard_odds(L: int, keys: dict, hits: np.ndarray, arch, lev, seed: int = 1, chunk: int = 25_000,
                     cut_bots: int = 5_000) -> pd.DataFrame:
    """Bootstrapped L-day windows (B draws, same for every strategy). Per strategy: mean correct picks and
    P(top 5), P(top 0.1%), P(top 1%) against the full field. keys: {strategy: per-day leaderboard key}.
    Adds 'switch when behind' (model, then fade 0.5 on second-half days below the field's TARGET_Q cutoff) and
    'noisy model' (a fresh lowest-noise model bot per window)."""
    D, n = hits.shape
    idx = np.random.default_rng(seed).integers(0, D, (B, L))
    cnt = np.zeros((B, D))
    np.add.at(cnt, (np.arange(B)[:, None], idx), 1)  # times each day is drawn
    tot = {s: cnt @ k for s, k in keys.items()}
    run, bc, bkd = np.zeros(B), np.zeros((B, cut_bots)), key(hits[:, :cut_bots])
    for i in range(L):
        behind = (i >= L / 2) & (run < np.quantile(bc, TARGET_Q, axis=1))
        run += np.where(behind, keys["fade 0.5"][idx[:, i]], keys["model"][idx[:, i]])
        bc += bkd[idx[:, i]]
    tot["switch when behind"] = run
    j = np.random.default_rng(seed + 1).choice(np.flatnonzero((arch == "model") & (lev == 0)), B)
    tot["noisy model"] = (cnt * key(hits[:, j]).T).sum(1)
    gt, eq = ({s: np.zeros(B) for s in tot} for _ in range(2))
    for a in range(0, n, chunk):
        w = cnt @ key(hits[:, a:a + chunk])
        for s, o in tot.items():
            gt[s] += (w > o[:, None]).sum(1)
            eq[s] += (w == o[:, None]).sum(1)
    p = lambda s, k: np.clip((k - gt[s]) / (eq[s] + 1), 0, 1).mean()  # random draw among exact ties
    return pd.DataFrame({s: {"mean correct": (o // 65536).mean(), "P(top 5)": p(s, 5), "P(top 0.1%)": p(s, n / 1000),
                             "P(top 1%)": p(s, n / 100)} for s, o in tot.items()}).T
