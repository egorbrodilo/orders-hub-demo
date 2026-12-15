"""db.py - схема и общие функции базы заказов (SQLite, только стандартная библиотека)."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "orders.sqlite"

# Порядок этапов: от нового заказа до денег на карте.
STATUSES = [
    ("new", "Новый"),
    ("work", "В работе"),
    ("review", "На проверке"),
    ("delivered", "Сдан"),
    ("paid", "Оплачен"),
]
STATUS_LABEL = dict(STATUSES)
ACTIVE = ("new", "work", "review")  # у этих заказов горит срок
HOT_HOURS = 24                      # меньше суток до срока - подсвечиваем

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  platform TEXT NOT NULL,          -- площадка, откуда пришёл заказ
  title TEXT NOT NULL,
  client TEXT,
  amount INTEGER NOT NULL DEFAULT 0, -- сумма, ₽
  status TEXT NOT NULL CHECK (status IN ('new','work','review','delivered','paid')),
  created_at TEXT NOT NULL,        -- ISO 8601
  deadline TEXT,                   -- ISO 8601, NULL - срок не указан
  delivered_at TEXT,
  paid_at TEXT
);
CREATE INDEX IF NOT EXISTS orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS orders_platform ON orders(platform);
"""


def connect(path: Path | str = DB_PATH) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def deadline_state(order: dict, now: datetime) -> str:
    """overdue / hot / ok / none - для подсветки срока."""
    if order["status"] not in ACTIVE or not order.get("deadline"):
        return "none"
    left = datetime.fromisoformat(order["deadline"]) - now
    if left.total_seconds() < 0:
        return "overdue"
    if left <= timedelta(hours=HOT_HOURS):
        return "hot"
    return "ok"


def list_orders(con: sqlite3.Connection, now: datetime, platform: str = "", status: str = "") -> list[dict]:
    sql, args = "SELECT * FROM orders WHERE 1=1", []
    if platform:
        sql += " AND platform = ?"
        args.append(platform)
    if status == "active":
        sql += " AND status IN ('new','work','review')"
    elif status:
        sql += " AND status = ?"
        args.append(status)
    out = []
    order_idx = {k: i for i, (k, _) in enumerate(STATUSES)}
    for r in con.execute(sql, args):
        o = dict(r)
        o["status_label"] = STATUS_LABEL[o["status"]]
        o["deadline_state"] = deadline_state(o, now)
        out.append(o)
    # Сначала горящие и просроченные, потом по этапу и сроку.
    rank = {"overdue": 0, "hot": 1, "ok": 2, "none": 3}
    out.sort(key=lambda o: (rank[o["deadline_state"]], order_idx[o["status"]], o["deadline"] or "9999"))
    return out


def summary(con: sqlite3.Connection, now: datetime, platform: str = "") -> dict:
    where, args = ("WHERE platform = ?", [platform]) if platform else ("", [])
    rows = [dict(r) for r in con.execute("SELECT * FROM orders " + where, args)]
    week_ago = (now - timedelta(days=7)).isoformat()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()

    def total(items):
        return {"sum": sum(o["amount"] for o in items), "n": len(items)}

    paid = [o for o in rows if o["status"] == "paid" and o["paid_at"]]
    by_status = {k: total([o for o in rows if o["status"] == k]) for k, _ in STATUSES}
    states = [deadline_state(o, now) for o in rows]
    return {
        "paid_week": total([o for o in paid if o["paid_at"] >= week_ago]),
        "paid_month": total([o for o in paid if o["paid_at"] >= month_start]),
        "in_progress": total([o for o in rows if o["status"] in ACTIVE]),
        "awaiting_payment": total([o for o in rows if o["status"] == "delivered"]),
        "by_status": by_status,
        "hot": states.count("hot"),
        "overdue": states.count("overdue"),
    }


def platforms(con: sqlite3.Connection) -> list[str]:
    return [r[0] for r in con.execute("SELECT DISTINCT platform FROM orders ORDER BY platform")]


def set_status(con: sqlite3.Connection, order_id: int, status: str, now: datetime) -> dict | None:
    if status not in STATUS_LABEL:
        raise ValueError("неизвестный статус: %s" % status)
    stamp = now.isoformat(timespec="seconds")
    cur = con.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    if cur is None:
        return None
    delivered_at = cur["delivered_at"]
    paid_at = cur["paid_at"]
    if status in ("delivered", "paid") and not delivered_at:
        delivered_at = stamp
    if status == "paid" and not paid_at:
        paid_at = stamp
    if status in ACTIVE:
        delivered_at, paid_at = None, None
    con.execute("UPDATE orders SET status=?, delivered_at=?, paid_at=? WHERE id=?", (status, delivered_at, paid_at, order_id))
    con.commit()
    o = dict(con.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone())
    o["status_label"] = STATUS_LABEL[o["status"]]
    o["deadline_state"] = deadline_state(o, now)
    return o
