"""Daily-pick backtest of the model against simple rules on the 12:00 AM pool (as in model_v2.ipynb and the
preliminary report's Figure 4). Used by notebooks/test.ipynb and notebooks/live.ipynb.

Rules, each taking one player per tier per pool day (a scratched pick is a miss):
  model        highest predicted P (column `p`)
  shrunk rate  season-to-date goal rate shrunk toward last season's (logit_shrunk_rate)
  poisson      P = 1 - exp(-ixG per game over the last 10)
  season rate  goal rate this season to date      } many ties, broken at random,
  streak       current goal streak                } averaged over N_DRAW draws
  random       uniform pick                       }
"""

import numpy as np
import pandas as pd

import model as M

FIXED = {"model": "p", "shrunk rate": "shrunk", "poisson": "poisson"}
TIED = {"season rate": "goal_rate_szntd", "streak": "goal_streak", "random": None}
STRATS = (*FIXED, *TIED)
COLORS = {"model": "tab:blue", "shrunk rate": "tab:orange", "poisson": "tab:green",
          "season rate": "tab:red", "streak": "tab:olive", "random": "tab:gray"}
POOL_NAMES = {1: "Stars", 2: "Steady scorers", 3: "Depth players"}
N_DRAW = 200


def label(s: str) -> str:
    return s if s in FIXED else f"{s} (mean)"


def prepare(d: pd.DataFrame) -> pd.DataFrame:
    """12:00 AM pool rows with the rule scores added. d needs `p` and the model.load() columns."""
    g = d[d.midnight].copy()
    g["shrunk"] = g.logit_shrunk_rate
    g["poisson"] = (1 - np.exp(-(np.exp(g.log_ixg_l10) - 0.01))).fillna(0)  # no games yet ranks last
    return g


def pick(g: pd.DataFrame, strategy: str, seed: int | None = None) -> pd.DataFrame:
    if strategy in FIXED:
        return M.picks(g, FIXED[strategy], midnight=False)
    key = TIED[strategy]
    g = g.assign(u=np.random.default_rng(seed).random(len(g)))
    by = ["u"] if key is None else [key, "u"]
    if key is not None:
        g[key] = g[key].fillna(-1)
    return g.sort_values(by).groupby(["date", "tier"]).tail(1).sort_values(["date", "tier"])


def run(g: pd.DataFrame, n_draw: int = N_DRAW) -> tuple[dict, dict]:
    """Picks and day tables per strategy. Tie-broken rules hold a list of n_draw of each."""
    PK, DY = {}, {}
    for s in STRATS:
        if s in FIXED:
            PK[s] = pick(g, s)
            DY[s] = M.days(PK[s])
        else:
            PK[s] = [pick(g, s, i) for i in range(n_draw)]
            DY[s] = [M.days(pk) for pk in PK[s]]
    return PK, DY


def _many(x):
    return x if isinstance(x, list) else [x]


def summary(PK: dict, DY: dict) -> pd.DataFrame:
    """Per strategy: hit rate per pool, correct picks, days with 2+ and 3 correct, Tims points, longest streak."""
    rows = {}
    for s in STRATS:
        r = [{**{f"pool {t} hit": dy[f"t{t}"].mean() for t in M.TIERS},
              "correct picks": dy.hits.sum(), "hits/day": dy.hits.mean(),
              "2+ days": (dy.hits >= 2).mean(), "3/3 days": (dy.hits == 3).mean(),
              "points": dy.points.sum(), "points/day": dy.points.mean(),
              "scratched picks": (~pk.played).mean(), "longest streak": M.streaks(dy.hits > 0).max()}
             for pk, dy in zip(_many(PK[s]), _many(DY[s]))]
        rows[label(s)] = pd.DataFrame(r).mean()
    return pd.DataFrame(rows).T


def bootstrap(DY: dict, col: str = "points", n: int = 2000, seed: int = 0) -> pd.DataFrame:
    """Paired bootstrap over days of model minus each rule (per-day `col`, tie-broken rules averaged over draws)."""
    rng = np.random.default_rng(seed)
    m = DY["model"][col]
    rows = {}
    for s in STRATS[1:]:
        diff = (m - pd.concat([dy[col] for dy in _many(DY[s])], axis=1).mean(axis=1)).to_numpy()
        bs = rng.choice(diff, (n, len(diff))).mean(1)
        rows[s] = {f"model - rule ({col}/day)": diff.mean(), "95% CI low": np.quantile(bs, 0.025),
                   "95% CI high": np.quantile(bs, 0.975)}
    return pd.DataFrame(rows).T


def disagreement(g: pd.DataFrame, PK: dict, other: str = "shrunk rate", gap: float = 0.02) -> pd.DataFrame:
    """Per pool: share of days the model and `other` pick different players, how often the model's P for the two
    players is within `gap` on those days, and how many of those picks scored."""
    k = ["date", "tier"]
    x = PK["model"][k + ["playerId", "p", "scored"]].merge(PK[other][k + ["playerId", "scored"]], on=k, suffixes=("", "_o"))
    x = x.merge(g[k + ["playerId", "p"]].rename(columns={"playerId": "playerId_o", "p": "p_o"}), on=k + ["playerId_o"])
    x["diff"] = x.playerId != x.playerId_o
    dd = x[x["diff"]].assign(gap=lambda t: t.p - t.p_o).groupby("tier")
    return pd.DataFrame({"days": x.groupby("tier").size(), "different pick": x.groupby("tier")["diff"].mean(),
                         f"P gap < {gap:.0%}": dd.gap.apply(lambda s: (s < gap).mean()), "median P gap": dd.gap.median(),
                         "max P gap": dd.gap.max(),
                         "model hits": dd.scored.sum(), f"{other} hits": dd.scored_o.sum()})


def cum_plot(ax, DY: dict):
    """Cumulative Tims points, bands = 5 to 95% over tie-break draws."""
    for s in STRATS:
        if s in FIXED:
            ax.plot(DY[s].index, DY[s].points.cumsum(), color=COLORS[s], label=s, lw=1.8 if s == "model" else 1.1)
        else:
            c = pd.concat([dy.points.cumsum() for dy in DY[s]], axis=1)
            ax.plot(c.index, c.mean(axis=1), color=COLORS[s], label=label(s), lw=1.1)
            ax.fill_between(c.index, c.quantile(0.05, axis=1), c.quantile(0.95, axis=1), color=COLORS[s], alpha=0.2, lw=0)
    ax.set_ylabel("cumulative points")
    ax.tick_params(axis="x", labelrotation=30, labelsize=7)


def pool_bars(ax, DY: dict):
    """Share of picks that scored per pool (tie-broken rules averaged over draws)."""
    w = 0.8 / len(STRATS)
    for i, s in enumerate(STRATS):
        rate = pd.concat([dy[["t1", "t2", "t3"]].mean() for dy in _many(DY[s])], axis=1).mean(axis=1)
        x = np.arange(3) + (i - (len(STRATS) - 1) / 2) * w
        ax.bar(x, rate, w, color=COLORS[s], label=label(s))
        for xi, v in zip(x, rate):
            ax.text(xi, v + 0.005, f"{v:.0%}", ha="center", fontsize=5)
    ax.set_xticks(range(3), [f"Pool {t}\n{POOL_NAMES[t]}" for t in M.TIERS])
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_ylabel("share of picks that scored")


def report_figure(DY: dict, title: str):
    import matplotlib.pyplot as plt

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw={"width_ratios": [1.3, 1]})
    cum_plot(a1, DY)
    a1.set_title("(a) Cumulative points")
    a1.legend(frameon=False, fontsize=7)
    pool_bars(a2, DY)
    a2.set_title("(b) Correct picks by pool")
    fig.suptitle(title, fontsize=11)
    fig.tight_layout()
    return fig
