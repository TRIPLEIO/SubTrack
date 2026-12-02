"""
Unit & integration tests untuk fitur History dan Trashbin (30-day retention).
Jalankan dengan: python -m unittest test_history_trash.py -v
"""

import os
import tempfile
import unittest
from datetime import datetime, timedelta

import database as db
import app as flask_app


class TestHistoryAndTrash(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.orig_db = db.DB_NAME
        db.DB_NAME = os.path.join(self.tmp_dir.name, "test_subtrack.db")
        db.init_db()
        flask_app.app.config["TESTING"] = True
        self.client = flask_app.app.test_client()

    def tearDown(self):
        db.DB_NAME = self.orig_db
        self.tmp_dir.cleanup()

    def test_archive_to_history_and_reactivate(self):
        db.add_subscription("Netflix", 54000, "Hiburan", "Bulanan", "2026-12-10")
        active = db.get_all_subscriptions()
        self.assertEqual(len(active), 1)
        sub_id = active[0]["id"]

        # Pindahkan ke History
        res = self.client.post(f"/archive/{sub_id}", follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(db.get_all_subscriptions()), 0)

        history = db.get_history_subscriptions()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["name"], "Netflix")

        # Cek halaman /history
        res_hist = self.client.get("/history")
        self.assertEqual(res_hist.status_code, 200)
        self.assertIn(b"Netflix", res_hist.data)

        # Aktifkan kembali dari History
        res_restore = self.client.post(
            f"/history/restore/{sub_id}", follow_redirects=True
        )
        self.assertEqual(res_restore.status_code, 200)
        self.assertEqual(len(db.get_history_subscriptions()), 0)
        self.assertEqual(len(db.get_all_subscriptions()), 1)

    def test_soft_delete_and_restore_from_trash(self):
        db.add_subscription("Spotify", 54990, "Musik", "Bulanan", "2026-12-15")
        sub_id = db.get_all_subscriptions()[0]["id"]

        # Soft delete -> masuk Trashbin
        res = self.client.post(f"/delete/{sub_id}", follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(db.get_all_subscriptions()), 0)

        trash = db.get_trash_subscriptions()
        self.assertEqual(len(trash), 1)
        self.assertEqual(trash[0]["name"], "Spotify")
        self.assertEqual(trash[0]["days_until_purge"], 30)

        # Cek halaman /trash
        res_trash = self.client.get("/trash")
        self.assertEqual(res_trash.status_code, 200)
        self.assertIn(b"Spotify", res_trash.data)
        self.assertIn(b"30 hari lagi", res_trash.data)

        # Pulihkan dari Trashbin
        self.client.post(f"/trash/restore/{sub_id}", follow_redirects=True)
        self.assertEqual(len(db.get_trash_subscriptions()), 0)
        self.assertEqual(len(db.get_all_subscriptions()), 1)

    def test_30_day_auto_purge(self):
        db.add_subscription("Lama", 10000, "Lainnya", "Bulanan", "2026-11-01")
        db.add_subscription("Baru", 20000, "Lainnya", "Bulanan", "2026-12-01")
        subs = {s["name"]: s["id"] for s in db.get_all_subscriptions()}

        now = datetime(2026, 12, 2, 12, 0, 0)
        db.delete_subscription(
            subs["Lama"], deleted_at=(now - timedelta(days=30)).isoformat(timespec="seconds")
        )
        db.delete_subscription(
            subs["Baru"], deleted_at=(now - timedelta(days=29)).isoformat(timespec="seconds")
        )

        # Item berusia 30 hari harus otomatis terhapus permanen; yang 29 hari masih ada (1 hari lagi)
        trash = db.get_trash_subscriptions(now=now)
        self.assertEqual(len(trash), 1)
        self.assertEqual(trash[0]["name"], "Baru")
        self.assertEqual(trash[0]["days_until_purge"], 1)

    def test_permanent_delete_and_empty_trash(self):
        db.add_subscription("A", 10000, "Cloud", "Bulanan", "2026-12-10")
        db.add_subscription("B", 20000, "Cloud", "Bulanan", "2026-12-11")
        ids = [s["id"] for s in db.get_all_subscriptions()]
        for sid in ids:
            db.delete_subscription(sid)

        self.assertEqual(db.count_trash(), 2)
        self.client.post(f"/trash/delete/{ids[0]}", follow_redirects=True)
        self.assertEqual(db.count_trash(), 1)

        self.client.post("/trash/empty", follow_redirects=True)
        self.assertEqual(db.count_trash(), 0)


if __name__ == "__main__":
    unittest.main()
