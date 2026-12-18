import os
import sqlite3
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL CHECK (kind IN ('spending', 'income', 'withdrawal')),
    amount      REAL NOT NULL,
    category    TEXT NOT NULL,
    merchant    TEXT NOT NULL DEFAULT '',
    note        TEXT NOT NULL DEFAULT '',
    method      TEXT NOT NULL DEFAULT 'Bank / QR',
    date        TEXT NOT NULL,          -- YYYY-MM-DD, local time
    time        TEXT NOT NULL DEFAULT '',
    via         TEXT NOT NULL,          -- receipt | text | web
    reference   TEXT,
    created_at  TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS tx_reference ON transactions(reference) WHERE reference IS NOT NULL AND reference != '';
CREATE INDEX IF NOT EXISTS tx_date ON transactions(date);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

FIELDS = ("kind", "amount", "category", "merchant", "note", "method", "date", "time", "via", "reference")


def path():
    return os.path.join(config.DATA_DIR, "budget.db")


@contextmanager
def connect():
    os.makedirs(config.DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(path(), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def add(**tx) -> int:
    now = config.now()
    tx.setdefault("date", now.strftime("%Y-%m-%d"))
    tx.setdefault("time", now.strftime("%H:%M"))
    tx["reference"] = tx.get("reference") or None
    values = {k: tx.get(k, "") for k in FIELDS}
    values["reference"] = tx["reference"]
    with connect() as c:
        cur = c.execute(
            f"INSERT INTO transactions ({', '.join(FIELDS)}, created_at) VALUES ({', '.join('?' * len(FIELDS))}, ?)",
            [values[k] for k in FIELDS] + [now.isoformat(timespec="seconds")],
        )
        return cur.lastrowid


def get(tx_id: int):
    with connect() as c:
        return c.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()


def find_reference(reference: str):
    if not reference:
        return None
    with connect() as c:
        return c.execute("SELECT * FROM transactions WHERE reference = ?", (reference,)).fetchone()


def update(tx_id: int, **fields):
    fields = {k: v for k, v in fields.items() if k in FIELDS}
    if not fields:
        return
    with connect() as c:
        c.execute(f"UPDATE transactions SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                  [*fields.values(), tx_id])


def delete(tx_id: int) -> bool:
    with connect() as c:
        return c.execute("DELETE FROM transactions WHERE id = ?", (tx_id,)).rowcount > 0


def last():
    with connect() as c:
        return c.execute("SELECT * FROM transactions ORDER BY id DESC LIMIT 1").fetchone()


def in_month(month: str):
    """month = 'YYYY-MM'"""
    with connect() as c:
        return c.execute("SELECT * FROM transactions WHERE substr(date, 1, 7) = ? ORDER BY date DESC, time DESC, id DESC",
                         (month,)).fetchall()


def on_day(day: str):
    with connect() as c:
        return c.execute("SELECT * FROM transactions WHERE date = ? ORDER BY time, id", (day,)).fetchall()


def all_rows():
    with connect() as c:
        return c.execute("SELECT * FROM transactions ORDER BY date, time, id").fetchall()


def months():
    with connect() as c:
        return [r[0] for r in c.execute("SELECT DISTINCT substr(date, 1, 7) FROM transactions ORDER BY 1 DESC")]


def summarize(rows) -> dict:
    out = {"income": 0.0, "spending": 0.0, "cash_spending": 0.0, "by_category": {}}
    for r in rows:
        if r["kind"] == "income":
            out["income"] += r["amount"]
        elif r["kind"] == "spending":
            out["spending"] += r["amount"]
            if r["method"] == "Cash":
                out["cash_spending"] += r["amount"]
            out["by_category"][r["category"]] = out["by_category"].get(r["category"], 0) + r["amount"]
    out["left"] = out["income"] - out["spending"]
    out["by_category"] = dict(sorted(out["by_category"].items(), key=lambda kv: -kv[1]))
    return out


def cash_in_hand() -> float:
    """Cash income + ATM withdrawals - cash spending, over all time (plus any /cashstart amount)."""
    with connect() as c:
        r = c.execute("""
            SELECT COALESCE(SUM(CASE
                WHEN kind = 'withdrawal' THEN amount
                WHEN kind = 'income' AND method = 'Cash' THEN amount
                WHEN kind = 'spending' AND method = 'Cash' THEN -amount
                ELSE 0 END), 0) FROM transactions""").fetchone()
        return round(r[0], 2)


def get_setting(key: str, default: str = "") -> str:
    with connect() as c:
        r = c.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return r[0] if r else default


def set_setting(key: str, value: str):
    with connect() as c:
        c.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                  (key, value))
