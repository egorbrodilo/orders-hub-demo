"""Тесты пульта: python3 -m unittest -v"""
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import db
import seed

NOW = datetime(2026, 3, 18, 12, 0, 0)


class HubTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.sqlite"
        seed.seed(30, 1, self.path, NOW)
        self.con = db.connect(self.path)

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_seed_count(self):
        self.assertEqual(len(db.list_orders(self.con, NOW)), 30)

    def test_deadline_states(self):
        base = {"status": "work"}
        self.assertEqual(db.deadline_state({**base, "deadline": (NOW - timedelta(hours=1)).isoformat()}, NOW), "overdue")
        self.assertEqual(db.deadline_state({**base, "deadline": (NOW + timedelta(hours=5)).isoformat()}, NOW), "hot")
        self.assertEqual(db.deadline_state({**base, "deadline": (NOW + timedelta(days=3)).isoformat()}, NOW), "ok")
        self.assertEqual(db.deadline_state({"status": "paid", "deadline": NOW.isoformat()}, NOW), "none")

    def test_hot_orders_first(self):
        rank = {"overdue": 0, "hot": 1, "ok": 2, "none": 3}
        states = [rank[o["deadline_state"]] for o in db.list_orders(self.con, NOW)]
        self.assertEqual(states, sorted(states))

    def test_platform_filter(self):
        p = db.platforms(self.con)[0]
        self.assertTrue(all(o["platform"] == p for o in db.list_orders(self.con, NOW, platform=p)))

    def test_status_flow_counts_money(self):
        o = db.list_orders(self.con, NOW, status="active")[0]
        before = db.summary(self.con, NOW)["paid_week"]["sum"]
        db.set_status(self.con, o["id"], "paid", NOW)
        after = db.summary(self.con, NOW)["paid_week"]["sum"]
        self.assertEqual(after - before, o["amount"])

    def test_bad_status(self):
        with self.assertRaises(ValueError):
            db.set_status(self.con, 1, "lost", NOW)


if __name__ == "__main__":
    unittest.main()
