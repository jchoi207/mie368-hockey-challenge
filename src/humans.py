"""Clean the hand-tabulated group-chat picks (data/raw/humans/picks_2026.csv) into data/clean/human_picks.csv.
Names are matched to that day's HCH pool tier (exact after normalising, else the closest name in the tier),
and Scored comes from the pool's MoneyPuck label (scratch = 0, empty if MoneyPuck has not posted the game yet).

uv run python src/humans.py
"""

import difflib

import pandas as pd

import clean
from challenge import norm

SRC = clean.RAW / "humans" / "picks_2026.csv"
OUT = clean.CLEAN / "human_picks.csv"
COLORS = {"Participant A": "9DC3E6", "Participant B": "A9D08E", "Participant C": "FFE699"}  # row fill when scored


def load_raw() -> pd.DataFrame:
    """Participants are anonymised as Participant A, B, C in order of first appearance in the sheet."""
    h = pd.read_csv(SRC, usecols=range(5)).dropna(subset=["Pool"])
    h.columns = ["tier", "typed", "participant", "scored_manual", "date"]  # sheet has Player/Pool headers swapped
    h["participant"] = h.participant.map({n: f"Participant {chr(65 + i)}" for i, n in enumerate(h.participant.unique())})
    h["date"] = pd.to_datetime(h.date.str.replace("/", "-"))
    h["tier"] = h.tier.astype(int)
    h["typed"] = h.typed.str.strip()
    return h.reset_index(drop=True)


def match(h: pd.DataFrame, pool: pd.DataFrame) -> pd.DataFrame:
    """Add the pool row each pick refers to. Raises if a name has no close match in its tier."""
    pool = pool.assign(key=pool.name.map(norm))
    rows = []
    for r in h.itertuples():
        t = pool[(pool.date == r.date) & (pool.tier == r.tier)]
        key = norm(r.typed)
        if key not in set(t.key):
            close = difflib.get_close_matches(key, t.key.tolist(), 1, 0.6)
            if not close:
                raise ValueError(f"{r.date.date()} tier {r.tier}: no match for {r.typed!r}")
            key = close[0]
        rows.append(t[t.key == key].iloc[0])
    m = pd.DataFrame(rows).reset_index(drop=True)
    return h.assign(player=m.name, playerId=m.playerId, team=m.team, gameId=m.gameId,
                    played=m.played, goals=m.goals)


def posted_games() -> set:
    """Game ids MoneyPuck has posted. A listed player who did not play in one was scratched (a miss)."""
    return set(pd.read_parquet(clean.CLEAN / "player_game.parquet", columns=["gameId"]).gameId)


def build() -> pd.DataFrame:
    pool = pd.read_parquet(clean.CLEAN / "pool.parquet")
    h = match(load_raw(), pool[pool.season == pool.season.max()])
    labeled = h.played | h.gameId.isin(posted_games())
    h["scored"] = pd.Series(pd.NA, index=h.index, dtype="Int8")
    h.loc[labeled, "scored"] = (h.goals.fillna(0) > 0).astype("int8")[labeled]
    h["gameId"] = h.gameId.astype("Int64")
    out = h[["date", "tier", "participant", "player", "playerId", "team", "gameId", "played", "scored", "typed"]]
    return out.sort_values(["date", "tier", "participant"]).reset_index(drop=True)


def to_excel(h: pd.DataFrame, path):
    """Same table as the CSV, with scored rows filled in the participant's colour."""
    from openpyxl.styles import PatternFill

    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        h.assign(date=h.date.dt.date).to_excel(xw, index=False, sheet_name="picks")
        ws = xw.sheets["picks"]
        for i, r in enumerate(h.itertuples(), start=2):
            if pd.notna(r.scored) and r.scored == 1:
                fill = PatternFill("solid", fgColor=COLORS[r.participant])
                for c in ws[i]:
                    c.fill = fill
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(len(str(c.value)) for c in col) + 2


if __name__ == "__main__":
    h = build()
    h.to_csv(OUT, index=False, date_format="%Y-%m-%d")
    to_excel(h, OUT.with_suffix(".xlsx"))
    fixed = h[h.typed.map(norm) != h.player.map(norm)]
    print(f"{len(h)} picks, {h.date.nunique()} days, {h.scored.isna().sum()} unlabeled. Wrote {OUT}")
    print("renamed:\n", fixed[["date", "tier", "participant", "typed", "player"]].to_string(index=False))
