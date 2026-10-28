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
src/        sources.py (fetchers), cache.py (download), clean.py (raw to tables), features.py (pre-game features)
tests/      test_clean.py, checks on the clean tables
notebooks/  walkthrough.ipynb traces one pick from raw files to clean tables
data/       raw/ and clean/, not in git
```

`data_plan.md` covers the cleaning fixes, table grain, and train/validation/test split.
