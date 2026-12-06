# Tim Hortons NHL Hockey Challenge predictor

MIE368 group 15. Predicts each skater's chance of scoring in a game, using only information from before puck drop, then picks the daily three-player set.

## Setup

Needs [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run python src/cache.py    # download raw data to data/raw (~340 MB, a few hours the first time)
uv run python src/clean.py    # build clean tables in data/clean (~20 s)
uv run pytest                 # check the clean tables
```

To pull new games later: `uv run python src/cache.py refresh`.

## Layout

```
src/        sources.py (fetchers), cache.py (download), clean.py (raw to tables), features.py (pre-game features),
            model.py (elastic-net logistic regression per pool), backtest.py (daily picks vs simple rules),
            sim.py (simulated leaderboard), humans.py (volunteer picks), challenge.py + discord_bot.py (pick bot)
tests/      test_clean.py, checks on the clean tables
notebooks/  see below
data/       raw/ and clean/, not in git
```

Notebooks, in reading order:

| notebook | what it does |
| --- | --- |
| `walkthrough.ipynb` | traces one pick from raw files to clean tables |
| `eda.ipynb` | exploratory analysis on the train seasons |
| `model.ipynb` | the final model: tuning, coefficients, validation backtest |
| `tree_models.ipynb` | random forest and gradient boosting vs the logistic regression |
| `strategy.ipynb` | boom or bust, teammate stacking, tier mispricing |
| `simulation.ipynb` | simulated 1,000,000-bot leaderboard and strategies on validation |
| `test.ipynb` | everything repeated once on the held-out test season |
| `live.ipynb` | the live 2026-27 season and the volunteer comparison |
| `figures.ipynb` | regenerates every report figure in `notebooks/figures/` |

Run notebooks in the project environment, for example
`uv run --with nbconvert jupyter nbconvert --to notebook --execute --inplace notebooks/test.ipynb`.

`data_plan.md` covers the cleaning fixes, table grain, and train/validation/test split.
