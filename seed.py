"""seed.py - заполняет базу вымышленными заказами для демонстрации пульта.

Все заказы, клиенты и суммы придуманы. Даты считаются от текущего момента,
поэтому в демо всегда есть горящие, просроченные и свежие оплаты.

    python3 seed.py            # 32 заказа в data/orders.sqlite
    python3 seed.py --count 40
"""
from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta

import db

PLATFORMS = ["FL.ru", "Kwork", "Freelance.ru", "Яндекс Услуги", "Студворк", "Прямой клиент"]

WORKS = [
    ("Telegram-бот записи клиентов", 9000, 18000),
    ("Отчёт по продажам Wildberries в Excel", 3000, 7000),
    ("Связка заявок с сайта в CRM", 6000, 15000),
    ("Дашборд выручки в Google Таблицах", 4000, 9000),
    ("Парсер цен конкурентов", 5000, 12000),
    ("Юнит-экономика товара для Ozon", 2500, 6000),
    ("Чат-бот ответов на частые вопросы", 7000, 16000),
    ("Автоотчёт по рекламе на почту", 3500, 8000),
    ("Лендинг для услуги", 6000, 14000),
    ("Перенос базы клиентов из Excel в CRM", 3000, 7000),
    ("Скрипт выгрузки заказов из маркетплейса", 4000, 10000),
    ("Финмодель для небольшого кафе", 5000, 11000),
    ("Бот-напоминание об оплате", 4000, 9000),
    ("Курсовая по финансовому анализу", 4000, 7000),
    ("Презентация для инвестора", 3000, 8000),
]

CLIENTS = [
    "Магазин одежды", "Автосервис", "Студия ремонта", "Кофейня", "Школа английского",
    "Салон красоты", "Селлер Wildberries", "Селлер Ozon", "Строительная бригада", "Онлайн-курс",
    "Мебельная мастерская", "Агентство недвижимости", "Фитнес-клуб", "Цветочный магазин", "Студент",
]

# Доли этапов в демо-базе: больше активных, чтобы пульт был живым.
STATUS_WEIGHTS = [("new", 5), ("work", 9), ("review", 5), ("delivered", 5), ("paid", 10)]


def make_order(rnd: random.Random, now: datetime) -> dict:
    title, lo, hi = rnd.choice(WORKS)
    status = rnd.choices([s for s, _ in STATUS_WEIGHTS], [w for _, w in STATUS_WEIGHTS])[0]
    amount = rnd.randrange(lo, hi + 1, 500)
    created = now - timedelta(days=rnd.randint(1, 35), hours=rnd.randint(0, 23))
    o = {
        "platform": rnd.choice(PLATFORMS),
        "title": title,
        "client": rnd.choice(CLIENTS),
        "amount": amount,
        "status": status,
        "created_at": created.isoformat(timespec="seconds"),
        "deadline": None,
        "delivered_at": None,
        "paid_at": None,
    }
    if status in db.ACTIVE:
        # от «просрочен на день» до «ещё неделя»; часть заказов попадает в горящие сутки
        o["deadline"] = (now + timedelta(hours=rnd.choice([-20, -3, 5, 14, 22, 30, 48, 72, 120, 160]))).isoformat(timespec="seconds")
        if rnd.random() < 0.1:
            o["deadline"] = None
    else:
        delivered = now - timedelta(days=rnd.randint(0, 25), hours=rnd.randint(1, 20))
        delivered = max(delivered, created + timedelta(hours=6))
        o["deadline"] = (delivered + timedelta(hours=rnd.randint(2, 48))).isoformat(timespec="seconds")
        o["delivered_at"] = delivered.isoformat(timespec="seconds")
        if status == "paid":
            paid = min(delivered + timedelta(hours=rnd.randint(2, 72)), now - timedelta(minutes=30))
            o["paid_at"] = paid.isoformat(timespec="seconds")
    return o


def seed(count: int = 32, seed_value: int = 7, path=db.DB_PATH, now: datetime | None = None) -> int:
    now = now or datetime.now().replace(microsecond=0)
    rnd = random.Random(seed_value)
    con = db.connect(path)
    with con:
        con.execute("DELETE FROM orders")
        con.execute("DELETE FROM sqlite_sequence WHERE name='orders'")
        for _ in range(count):
            o = make_order(rnd, now)
            con.execute(
                "INSERT INTO orders (platform,title,client,amount,status,created_at,deadline,delivered_at,paid_at) "
                "VALUES (:platform,:title,:client,:amount,:status,:created_at,:deadline,:delivered_at,:paid_at)", o)
    n = con.execute("SELECT count(*) FROM orders").fetchone()[0]
    con.close()
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Демо-заказы для пульта")
    ap.add_argument("--count", type=int, default=32)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    print("Готово, вымышленных заказов: %d, база %s" % (seed(a.count, a.seed), db.DB_PATH.relative_to(db.ROOT)))
