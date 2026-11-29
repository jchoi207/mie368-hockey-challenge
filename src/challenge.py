"""Storage, scoring and leaderboard for the Discord Hockey Challenge picks. Used by discord_bot.py.

uv run python src/challenge.py export              # write data/bot/picks.csv
uv run python src/challenge.py import sheet.csv    # load picks made before the bot (same columns as the export)
uv run python src/challenge.py score               # score finished games now
uv run python src/challenge.py leaderboard         # print last week's leaderboard
"""

import csv
import sqlite3
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sources import S, hch_get, nhl_boxscore, nhl_schedule

DIR = Path(__file__).resolve().parents[1] / "data" / "bot"
DB = DIR / "challenge.db"
CSV = DIR / "picks.csv"
POINTS = {0: 0, 1: 10, 2: 25, 3: 100}  # Tims points by number of picks that scored
COLS = ["Pool", "Player", "Participant", "Scored", "Pool Date", "Notes"]


def connect() -> sqlite3.Connection:
    DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.executescript("""
        CREATE TABLE IF NOT EXISTS pool (
            date TEXT, tier INT, player_id INT, name TEXT, team TEXT, opp TEXT, home INT,
            game_id INT, start_utc TEXT, PRIMARY KEY (date, tier, player_id));
        CREATE TABLE IF NOT EXISTS picks (
            date TEXT, tier INT, participant TEXT, user_id INT, player_id INT, player_name TEXT,
            scored INT, notes TEXT DEFAULT '', picked_at TEXT, PRIMARY KEY (date, tier, participant));
        CREATE TABLE IF NOT EXISTS posts (date TEXT PRIMARY KEY, posted_at TEXT);
        CREATE TABLE IF NOT EXISTS options (
            message_id INT, emoji TEXT, date TEXT, tier INT, player_id INT, name TEXT,
            PRIMARY KEY (message_id, emoji));
        CREATE TABLE IF NOT EXISTS leaderboards (week TEXT PRIMARY KEY, posted_at TEXT);
    """)
    if "source" not in [r[1] for r in con.execute("PRAGMA table_info(picks)")]:
        con.execute("ALTER TABLE picks ADD COLUMN source TEXT")  # 'reaction', or NULL for imported/old picks
    return con


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return " ".join(s.lower().replace(".", "").split())


# --- pool ---


def save_pool(con, d: date, hch: dict):
    """Snapshot today's HCH pool with each player's game id and start time from the NHL schedule."""
    games = {}
    for g in nhl_schedule(d.isoformat()):
        for side in ("awayTeam", "homeTeam"):
            games[g[side]["abbrev"]] = (g["id"], g["startTimeUTC"])
    for lst in hch["playerLists"]:
        for p in lst["players"]:
            gid, start = games.get(p["team"], (None, None))
            con.execute(
                "INSERT OR REPLACE INTO pool VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    d.isoformat(),
                    lst["id"],
                    p["nhlPlayerId"],
                    p["fullName"],
                    p["team"],
                    p["opponentTeam"],
                    p["homeAway"] == "HOME",
                    gid,
                    start,
                ),
            )
    con.commit()


def save_options(con, message_id: int, d: str, tier: int, opts: list[tuple[str, int, str]]):
    """Which emoji on a posted message means which player. opts: (emoji, player_id, name)."""
    con.executemany(
        "INSERT OR REPLACE INTO options VALUES (?,?,?,?,?,?)",
        [(message_id, e, d, tier, pid, name) for e, pid, name in opts],
    )
    con.commit()


# --- picks ---


def set_reaction_picks(con, d: str, tier: int, picks: dict[str, tuple[int, int, str]]):
    """Replace a tier's reaction picks. picks: participant -> (user_id, player_id, name). Reaction picks
    that are gone (reaction removed, or flagged double) are deleted. Scored and notes kept if the player is unchanged."""
    old = {
        r["participant"]: r
        for r in con.execute("SELECT * FROM picks WHERE date=? AND tier=?", (d, tier))
    }
    for who, r in old.items():
        if r["source"] == "reaction" and who not in picks:
            con.execute(
                "DELETE FROM picks WHERE date=? AND tier=? AND participant=?", (d, tier, who)
            )
    for who, (uid, pid, name) in picks.items():
        o = old.get(who)
        same = o is not None and o["player_id"] == pid
        con.execute(
            "INSERT OR REPLACE INTO picks VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                d,
                tier,
                who,
                uid,
                pid,
                name,
                o["scored"] if same else None,
                o["notes"] if o else "",
                o["picked_at"] if same else now_utc(),
                "reaction",
            ),
        )
    con.commit()


# --- scoring ---


def score_pending(con) -> int:
    """Fill `scored` for picks whose games are final. A player missing from every final box score
    (scratched) scores 0 once all of that day's games are final. Manually set values are kept."""
    dates = [
        r[0]
        for r in con.execute(
            "SELECT DISTINCT date FROM picks WHERE scored IS NULL AND player_id IS NOT NULL AND date <= ?",
            (date.today().isoformat(),),
        )
    ]
    n = 0
    for d in dates:
        games = nhl_schedule(d)
        final = [g for g in games if g["gameState"] in ("OFF", "FINAL")]
        goals = {}
        for g in final:
            box = nhl_boxscore(g["id"])["playerByGameStats"]
            for side in ("homeTeam", "awayTeam"):
                for pos in ("forwards", "defense"):
                    for p in box[side][pos]:
                        goals[p["playerId"]] = p["goals"]
        all_final = bool(games) and len(final) == len(games)
        for r in con.execute(
            "SELECT tier, participant, player_id FROM picks WHERE date=? AND scored IS NULL AND player_id IS NOT NULL",
            (d,),
        ).fetchall():
            if r["player_id"] in goals or all_final:
                con.execute(
                    "UPDATE picks SET scored=? WHERE date=? AND tier=? AND participant=?",
                    (
                        int(goals.get(r["player_id"], 0) > 0),
                        d,
                        r["tier"],
                        r["participant"],
                    ),
                )
                n += 1
    con.commit()
    if n:
        export(con)
    return n


# --- leaderboard ---


def daily_points(con, start: str, end: str) -> dict[str, int]:
    rows = con.execute(
        "SELECT participant, date, SUM(scored) AS hits FROM picks "
        "WHERE date BETWEEN ? AND ? GROUP BY participant, date",
        (start, end),
    )
    pts = {}
    for r in rows:
        pts[r["participant"]] = pts.get(r["participant"], 0) + POINTS[r["hits"] or 0]
    return pts


def leaderboard(con, week_start: date, members: list[str] | None = None) -> str:
    """Week (Mon to Sun) and season-to-date points. members limits who is shown."""
    week_end = week_start + timedelta(days=6)
    week = daily_points(con, week_start.isoformat(), week_end.isoformat())
    total = daily_points(con, "0000", week_end.isoformat())
    names = members or sorted(total)
    names = sorted(names, key=lambda n: (-week.get(n, 0), -total.get(n, 0), n))
    lines = [f"🏆 **Leaderboard, week of {week_start:%b %-d} to {week_end:%b %-d}**"]
    medals = ["🥇", "🥈", "🥉"]
    for i, n in enumerate(names):
        rank = medals[i] if i < 3 else f"{i + 1}."
        lines.append(
            f"{rank} **{n}**: {week.get(n, 0)} pts this week, {total.get(n, 0)} total"
        )
    pending = con.execute(
        "SELECT COUNT(*) FROM picks WHERE scored IS NULL AND date BETWEEN ? AND ?",
        (week_start.isoformat(), week_end.isoformat()),
    ).fetchone()[0]
    if pending:
        lines.append(f"_{pending} picks not scored yet._")
    lines.append("_1 scorer = 10, 2 = 25, all 3 = 100._")
    return "\n".join(lines)


# --- table export / import ---


def export(con, path: Path | None = None):
    path = path or CSV
    rows = con.execute(
        "SELECT * FROM picks ORDER BY date, tier, participant"
    ).fetchall()
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for r in rows:
            w.writerow(
                [
                    r["tier"],
                    r["player_name"],
                    r["participant"],
                    "" if r["scored"] is None else r["scored"],
                    r["date"].replace("-", "/"),
                    r["notes"],
                ]
            )


def lookup_ids(d: str) -> dict[str, int]:
    """Player name -> NHL id from that day's HCH pool (archive, or today's live pool)."""
    h = hch_get("history", datetime=f"{d}T17:00:00.000Z")
    if not h:
        h = hch_get("picks")
        if not h or h["dateTimeAvailable"][:10] != d:
            return {}
    return {
        norm(p["fullName"]): p["nhlPlayerId"]
        for l in h["playerLists"]
        for p in l["players"]
    }


def search_id(name: str) -> int | None:
    """NHL player search, for players not in HCH's pool. Exact name, else unique last name + first initial
    (HCH says Nicholas Robertson, NHL says Nick)."""
    first, last = norm(name).split(" ", 1)
    for q, ok in (
        (name, lambda n: n == norm(name)),
        (last, lambda n: n.split(" ", 1)[-1] == last and n[0] == first[0]),
    ):
        r = S.get(
            "https://search.d3.nhle.com/api/v1/search/player",
            params={"culture": "en-us", "limit": 50, "q": q, "active": "true"},
        ).json()
        hits = {int(p["playerId"]) for p in r if ok(norm(p["name"]))}
        if len(hits) == 1:
            return hits.pop()
    return None


def import_csv(con, path: str):
    """Rows in the export's column order. Blank Scored gets filled by score_pending()."""
    with open(path, newline="") as f:
        rows = list(csv.reader(f))[1:]
    ids = {}
    for tier, name, who, scored, d, *notes in rows:
        if not name:
            continue
        d = d.replace("/", "-")
        if d not in ids:
            ids[d] = lookup_ids(d)
        pid = ids[d].get(norm(name)) or search_id(name)
        if pid is None:
            print(f"No NHL id for {name} on {d}, it won't be auto-scored")
        con.execute(
            "INSERT OR REPLACE INTO picks (date, tier, participant, player_id, player_name, scored, notes, picked_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                d,
                int(tier),
                who,
                pid,
                name,
                int(scored) if scored.strip() else None,
                notes[0] if notes else "",
                now_utc(),
            ),
        )
    con.commit()
    print(f"Imported {len(rows)} rows")


if __name__ == "__main__":
    con = connect()
    cmd = sys.argv[1:] or ["export"]
    if cmd[0] == "import":
        import_csv(con, cmd[1])
        score_pending(con)
        export(con)
    elif cmd[0] == "score":
        print(f"Scored {score_pending(con)} picks")
    elif cmd[0] == "leaderboard":
        today = date.today()
        print(leaderboard(con, today - timedelta(days=today.weekday() + 7)))
        sys.exit()
    export(con)
    print(f"Wrote {CSV}")
