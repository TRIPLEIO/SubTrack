"""
Unit & integration tests untuk fitur History dan Trashbin (30-day retention).
Jalankan dengan: python -m unittest test_history_trash.py -v
"""

import os
import tempfile
import unittest
from datetime import date, timedelta

import app as flask_app
import database as db
import gcal_service as gcal


class TestHistoryAndTrash(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.orig_db = db.DB_PATH
        db.DB_PATH = os.path.join(self.tmp_dir.name, "test_subtrack.db")
        db.init_db()
        flask_app.app.config["TESTING"] = True
        self.client = flask_app.app.test_client()
        self.user_email = gcal.GUEST_USER["email"]
        self.client.post("/auth/guest")

    def tearDown(self):
        db.DB_PATH = self.orig_db
        self.tmp_dir.cleanup()

    def test_archive_to_history_and_reactivate(self):
        db.add_subscription(self.user_email, "Netflix", 54000, "Hiburan", "Bulanan", "2026-12-10")
        active = db.get_all_subscriptions(self.user_email)
        self.assertEqual(len(active), 1)
        sub_id = active[0]["id"]

        # Pindahkan ke History
        res = self.client.post(f"/archive/{sub_id}", follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(db.get_all_subscriptions(self.user_email)), 0)

        history = db.get_history_subscriptions(self.user_email)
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
        self.assertEqual(len(db.get_history_subscriptions(self.user_email)), 0)
        self.assertEqual(len(db.get_all_subscriptions(self.user_email)), 1)

    def test_soft_delete_and_restore_from_trash(self):
        db.add_subscription(self.user_email, "Spotify", 54990, "Musik", "Bulanan", "2026-12-15")
        sub_id = db.get_all_subscriptions(self.user_email)[0]["id"]

        # Soft delete -> masuk Trashbin (termasuk proteksi double-delete)
        res = self.client.post(f"/delete/{sub_id}", follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.client.post(f"/delete/{sub_id}", follow_redirects=True)
        self.assertEqual(len(db.get_all_subscriptions(self.user_email)), 0)

        trash = db.get_trash_subscriptions(self.user_email)
        self.assertEqual(len(trash), 1)
        self.assertEqual(trash[0]["name"], "Spotify")
        self.assertEqual(trash[0]["previous_status"], "active")

        # Cek halaman /trash
        res_trash = self.client.get("/trash")
        self.assertEqual(res_trash.status_code, 200)
        self.assertIn(b"Spotify", res_trash.data)
        self.assertIn(b"30 hari lagi", res_trash.data)

        # Pulihkan dari Trashbin
        self.client.post(f"/trash/restore/{sub_id}", follow_redirects=True)
        self.assertEqual(len(db.get_trash_subscriptions(self.user_email)), 0)
        self.assertEqual(len(db.get_all_subscriptions(self.user_email)), 1)

    def test_30_day_auto_purge(self):
        db.add_subscription(self.user_email, "Lama", 10000, "Lainnya", "Bulanan", "2026-11-01")
        db.add_subscription(self.user_email, "Baru", 20000, "Lainnya", "Bulanan", "2026-12-01")
        subs = {s["name"]: s["id"] for s in db.get_all_subscriptions(self.user_email)}

        db.move_to_trash(subs["Lama"], self.user_email)
        db.move_to_trash(subs["Baru"], self.user_email)

        today = date.today()
        with db.get_connection() as conn:
            conn.execute(
                "UPDATE subscriptions SET deleted_at = ? WHERE id = ?",
                ((today - timedelta(days=30)).isoformat(), subs["Lama"]),
            )
            conn.execute(
                "UPDATE subscriptions SET deleted_at = ? WHERE id = ?",
                ((today - timedelta(days=29)).isoformat(), subs["Baru"]),
            )

        # Item berusia 30 hari harus otomatis terhapus permanen; yang 29 hari masih ada
        trash = db.get_trash_subscriptions(self.user_email)
        self.assertEqual(len(trash), 1)
        self.assertEqual(trash[0]["name"], "Baru")

        res_trash = self.client.get("/trash")
        self.assertEqual(res_trash.status_code, 200)
        self.assertIn(b"1 hari lagi", res_trash.data)

    def test_permanent_delete_and_empty_trash(self):
        db.add_subscription(self.user_email, "A", 10000, "Cloud", "Bulanan", "2026-12-10")
        db.add_subscription(self.user_email, "B", 20000, "Cloud", "Bulanan", "2026-12-11")
        ids = [s["id"] for s in db.get_all_subscriptions(self.user_email)]
        for sid in ids:
            db.move_to_trash(sid, self.user_email)

        self.assertEqual(len(db.get_trash_subscriptions(self.user_email)), 2)
        self.client.post(f"/trash/delete/{ids[0]}", follow_redirects=True)
        self.assertEqual(len(db.get_trash_subscriptions(self.user_email)), 1)

        self.client.post("/trash/empty", follow_redirects=True)
        self.assertEqual(len(db.get_trash_subscriptions(self.user_email)), 0)

    def test_batch_restore_from_history_and_trash(self):
        id1 = db.add_subscription(self.user_email, "One", 10000, "Cloud", "Bulanan", "2026-12-10")
        id2 = db.add_subscription(self.user_email, "Two", 20000, "Cloud", "Bulanan", "2026-12-11")

        db.archive_subscription(id1, self.user_email)
        db.archive_subscription(id2, self.user_email)
        self.client.post("/history/batch-restore", data={"ids": [str(id1), str(id2)]})
        self.assertEqual(len(db.get_all_subscriptions(self.user_email)), 2)

        db.move_to_trash(id1, self.user_email)
        db.move_to_trash(id2, self.user_email)
        self.client.post("/trash/batch-restore", data={"ids": [str(id1), str(id2)]})
        self.assertEqual(len(db.get_all_subscriptions(self.user_email)), 2)


if __name__ == "__main__":
    unittest.main()
