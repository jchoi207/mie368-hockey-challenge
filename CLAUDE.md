# MIE368 project: Hockey Challenge predictor

Predict P(skater scores at least 1 goal) per game from pre-game info only, then pick 3 players per day (one per tier) from the Hockey Challenge pool. Proposal: `submissions/MIE368_Project_Proposal.pdf`. Details: `data_plan.md`.

## Commands

- `uv sync`. Never pip install.
- `uv run python src/cache.py [step]` downloads to `data/raw`. `refresh` re-pulls the current season only.
- `uv run python src/clean.py` rebuilds `data/clean/*.parquet` and prints a summary. Then `uv run pytest` checks the tables (`tests/test_clean.py`, known source gaps listed at the top). Rerun both after any change to `clean.py` or a `cache.py refresh`.

## Data rules

- `data/raw` holds unmodified source responses. Never edit them. All fixes go in `src/clean.py`.
- Labels and "played" come from MoneyPuck, never from HCH `scored` or notes (unreliable).
- Grain is player x game. Features use only games strictly before the target game's date.
- Split by season, never randomly: use the `split` column (`SPLITS` in `clean.py`, see `data_plan.md` section 4). EDA and fitting on `train` only, calibration on `val`, `test` touched once.
- HCH API needs the `Origin: https://hockeychallengehelper.com` header. Keep requests slow.

## Style

- No verbosity, in code, docs, or replies. Say only what's needed.
- No em dashes. Use periods, commas, or parentheses.
- Figures at dpi 150 unless stated otherwise.

## Layout

`src/` for modules, `notebooks/` for notebooks. Notebooks add `../src` to `sys.path` and take paths from `clean.RAW` and `clean.CLEAN`.
