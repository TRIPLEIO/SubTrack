"""
Unit & integration tests untuk fitur offline-first:
- Batch archive/delete & Selection/Reset UI
- Offline JSON backup & restore
- Local CSV/JSON report export
- Preferences side panel (Light/Dark Mode, Privacy Policy) & Monthly Calendar widget
Jalankan dengan: python -m unittest test_offline_features.py -v
"""

import io
import json
import os
import tempfile
import unittest

import app as flask_app
import database as db


class TestOfflineFeatures(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.orig_db = db.DB_NAME
        db.DB_NAME = os.path.join(self.tmp_dir.name, "test_offline.db")
        db.init_db()
        flask_app.app.config["TESTING"] = True
        self.client = flask_app.app.test_client()

    def tearDown(self):
        db.DB_NAME = self.orig_db
        self.tmp_dir.cleanup()

    def test_batch_archive_and_delete(self):
        db.add_subscription("Netflix", 54000, "Hiburan", "Bulanan", "2026-12-10")
        db.add_subscription("Spotify", 54990, "Musik", "Bulanan", "2026-12-11")
        db.add_subscription("iCloud", 15000, "Cloud", "Bulanan", "2026-12-12")
        subs = db.get_all_subscriptions()
        ids = [str(s["id"]) for s in subs[:2]]

        res = self.client.post("/batch/archive", data={"ids": ids}, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(db.get_history_subscriptions()), 2)
        self.assertEqual(len(db.get_all_subscriptions()), 1)

        rem_id = str(db.get_all_subscriptions()[0]["id"])
        res_del = self.client.post("/batch/delete", data={"ids": [rem_id]}, follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertEqual(len(db.get_all_subscriptions()), 0)
        self.assertEqual(db.count_trash(), 1)

    def test_backup_and_restore_json(self):
        db.add_subscription("Canva", 120000, "Produktivitas", "Bulanan", "2026-12-20", currency="IDR")
        sub_id = db.get_all_subscriptions()[0]["id"]
        db.archive_subscription(sub_id)

        # Export backup
        res = self.client.get("/api/backup")
        self.assertEqual(res.status_code, 200)
        self.assertIn("attachment; filename=\"subtrack-backup-", res.headers.get("Content-Disposition", ""))
        payload = json.loads(res.data.decode("utf-8"))
        self.assertTrue(payload["offline"])
        self.assertEqual(len(payload["subscriptions"]), 1)

        # Clear DB, then restore from uploaded JSON file
        db.restore_all_records([])
        self.assertEqual(len(db.export_all_records()), 0)

        upload = (io.BytesIO(res.data), "backup.json")
        res_restore = self.client.post(
            "/api/restore",
            data={"file": upload},
            content_type="multipart/form-data",
        )
        self.assertEqual(res_restore.status_code, 200)
        restore_json = json.loads(res_restore.data.decode("utf-8"))
        self.assertTrue(restore_json["ok"])
        self.assertEqual(restore_json["count"], 1)
        self.assertEqual(len(db.get_history_subscriptions()), 1)

    def test_restore_invalid_payload_returns_400(self):
        bad_file = (io.BytesIO(b'{"invalid": true}'), "bad.json")
        res = self.client.post(
            "/api/restore",
            data={"file": bad_file},
            content_type="multipart/form-data",
        )
        self.assertEqual(res.status_code, 400)

    def test_export_report_csv_and_json(self):
        db.add_subscription("YouTube", 59000, "Hiburan", "Bulanan", "2026-12-08")

        res_csv = self.client.get("/api/export/report?format=csv")
        self.assertEqual(res_csv.status_code, 200)
        self.assertIn("text/csv", res_csv.content_type)
        csv_text = res_csv.data.decode("utf-8")
        self.assertIn("YouTube", csv_text)
        self.assertIn("active", csv_text)

        res_json = self.client.get("/api/export/report?format=json")
        self.assertEqual(res_json.status_code, 200)
        report = json.loads(res_json.data.decode("utf-8"))
        self.assertEqual(report["summary"]["active_count"], 1)
        self.assertEqual(report["items"][0]["name"], "YouTube")

    def test_ui_renders_controls_preferences_and_calendar(self):
        db.add_subscription("Notion", 10, "Produktivitas", "Bulanan", "2026-12-05", currency="USD")
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        html = res.data.decode("utf-8")
        self.assertIn("multi-select-toggle", html)
        self.assertIn("select-all-btn", html)
        self.assertIn("reset-all-btn", html)
        self.assertIn("prefs-panel", html)
        self.assertIn("Light Mode", html)
        self.assertIn("Dark Mode", html)
        self.assertIn("Privacy Policy", html)
        self.assertIn("calendar-panel", html)


if __name__ == "__main__":
    unittest.main()
