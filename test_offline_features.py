"""
Unit & integration tests untuk fitur offline-first:
- Batch archive/delete & Selection/Reset UI
- Offline JSON backup & restore
- Local CSV/JSON report export
- Preferences side panel (Light/Dark Mode, Privacy Policy) & Monthly Calendar widget
- Server-side form validation preserving submitted values
Jalankan dengan: python -m unittest test_offline_features.py -v
"""

import io
import json
import os
import tempfile
import unittest

import app as flask_app
import database as db
import gcal_service as gcal


class TestOfflineFeatures(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.orig_db = db.DB_PATH
        db.DB_PATH = os.path.join(self.tmp_dir.name, "test_offline.db")
        db.init_db()
        flask_app.app.config["TESTING"] = True
        self.client = flask_app.app.test_client()
        self.user_email = gcal.GUEST_USER["email"]
        self.client.post("/auth/guest")

    def tearDown(self):
        db.DB_PATH = self.orig_db
        self.tmp_dir.cleanup()

    def test_batch_archive_and_delete(self):
        db.add_subscription(self.user_email, "Netflix", 54000, "Hiburan", "Bulanan", "2026-12-10")
        db.add_subscription(self.user_email, "Spotify", 54990, "Musik", "Bulanan", "2026-12-11")
        db.add_subscription(self.user_email, "iCloud", 15000, "Cloud", "Bulanan", "2026-12-12")
        subs = db.get_all_subscriptions(self.user_email)
        ids = [str(s["id"]) for s in subs[:2]]

        res = self.client.post("/batch/archive", data={"ids": ids}, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(db.get_history_subscriptions(self.user_email)), 2)
        self.assertEqual(len(db.get_all_subscriptions(self.user_email)), 1)

        rem_id = str(db.get_all_subscriptions(self.user_email)[0]["id"])
        res_del = self.client.post("/batch/delete", data={"ids": [rem_id]}, follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertEqual(len(db.get_all_subscriptions(self.user_email)), 0)
        self.assertEqual(len(db.get_trash_subscriptions(self.user_email)), 1)

    def test_backup_and_restore_json(self):
        db.add_subscription(
            self.user_email, "Canva", 120000, "Produktivitas", "Bulanan", "2026-12-20", currency="IDR"
        )
        sub_id = db.get_all_subscriptions(self.user_email)[0]["id"]
        db.archive_subscription(sub_id, self.user_email)

        # Export backup
        res = self.client.get("/api/backup")
        self.assertEqual(res.status_code, 200)
        self.assertIn("subtrack-backup.json", res.headers.get("Content-Disposition", ""))
        payload = json.loads(res.data.decode("utf-8"))
        self.assertEqual(len(payload["subscriptions"]), 1)

        # Clear DB, then restore from uploaded JSON file
        db.restore_user_records(self.user_email, [])
        self.assertEqual(len(db.get_all_user_records(self.user_email)), 0)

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
        self.assertEqual(len(db.get_history_subscriptions(self.user_email)), 1)

    def test_restore_invalid_payload_returns_400(self):
        bad_file = (io.BytesIO(b'{"invalid": true}'), "bad.json")
        res = self.client.post(
            "/api/restore",
            data={"file": bad_file},
            content_type="multipart/form-data",
        )
        self.assertEqual(res.status_code, 400)

    def test_export_report_csv_and_json(self):
        db.add_subscription(self.user_email, "YouTube", 59000, "Hiburan", "Bulanan", "2026-12-08")

        res_csv = self.client.get("/api/export-report?format=csv")
        self.assertEqual(res_csv.status_code, 200)
        self.assertIn("text/csv", res_csv.content_type)
        csv_text = res_csv.data.decode("utf-8")
        self.assertIn("YouTube", csv_text)
        self.assertIn("59000", csv_text)

        res_json = self.client.get("/api/export-report?format=json")
        self.assertEqual(res_json.status_code, 200)
        report = json.loads(res_json.data.decode("utf-8"))
        self.assertEqual(len(report["subscriptions"]), 1)
        self.assertEqual(report["subscriptions"][0]["name"], "YouTube")

    def test_ui_renders_controls_preferences_and_calendar(self):
        db.add_subscription(
            self.user_email, "Notion", 10, "Produktivitas", "Bulanan", "2026-12-05", currency="USD"
        )
        self.client.post("/api/language", json={"lang": "en"})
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

    def test_add_validation_error_preserves_submitted_values(self):
        res = self.client.post(
            "/add",
            data={
                "name": "MyService",
                "price": "125000",
                "currency": "USD",
                "category": "Cloud",
                "billing_cycle": "Tahunan",
                "next_billing_date": "invalid-date",
            },
        )
        self.assertEqual(res.status_code, 400)
        html = res.data.decode("utf-8")
        self.assertIn("form-error", html)
        self.assertIn('value="MyService"', html)
        self.assertIn('value="125000"', html)
        self.assertIn('action="/add"', html)

    def test_non_finite_prices_rejected_in_add_and_restore(self):
        for bad_price in ("inf", "1e309", "nan", "-5"):
            res = self.client.post(
                "/add",
                data={
                    "name": "BadPriceSub",
                    "price": bad_price,
                    "currency": "IDR",
                    "category": "Cloud",
                    "billing_cycle": "Bulanan",
                    "next_billing_date": "2026-12-20",
                },
            )
            self.assertEqual(res.status_code, 400, bad_price)

        bad_backup = json.dumps(
            {
                "subscriptions": [
                    {
                        "name": "InfSub",
                        "price": "1e309",
                        "currency": "IDR",
                        "category": "Cloud",
                        "billing_cycle": "Bulanan",
                        "next_billing_date": "2026-12-20",
                    }
                ]
            }
        ).encode("utf-8")
        res_restore = self.client.post(
            "/api/restore",
            data={"file": (io.BytesIO(bad_backup), "inf.json")},
            content_type="multipart/form-data",
        )
        self.assertEqual(res_restore.status_code, 400)

    def test_language_redirect_blocks_external_referer(self):
        res_ext = self.client.post(
            "/api/language",
            data={"lang": "en"},
            headers={"Referer": "https://evil.example/phish"},
        )
        self.assertEqual(res_ext.status_code, 302)
        self.assertEqual(res_ext.headers["Location"], "/")

        res_local = self.client.post(
            "/api/language",
            data={"lang": "id"},
            headers={"Referer": "http://localhost/history"},
        )
        self.assertEqual(res_local.status_code, 302)
        self.assertEqual(res_local.headers["Location"], "/history")


if __name__ == "__main__":
    unittest.main()
