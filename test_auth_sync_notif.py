"""
Unit & integration tests untuk:
- Auth & Mode Menu (Guest Mode vs. Signed-In Mode + minimal calendar.events scope)
- Google Calendar Sync (Signed-In only, eventId deduplication, offline handling)
- Theme & 3 Accent Colors + Privacy Policy
- Payment Notification System UI
Jalankan dengan: python -m unittest test_auth_sync_notif.py -v
"""

import json
import os
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

import app as flask_app
import auth
import calendar_sync
import database as db


class TestAuthSyncAndNotifications(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.orig_db = db.DB_NAME
        db.DB_NAME = os.path.join(self.tmp_dir.name, "test_auth_sync.db")
        db.init_db()
        flask_app.app.config["TESTING"] = True
        self.client = flask_app.app.test_client()

    def tearDown(self):
        db.DB_NAME = self.orig_db
        self.tmp_dir.cleanup()

    def test_guest_mode_locks_calendar_sync(self):
        status_res = self.client.get("/auth/status")
        self.assertEqual(status_res.status_code, 200)
        status_data = json.loads(status_res.data.decode("utf-8"))
        self.assertEqual(status_data["mode"], "guest")
        self.assertFalse(status_data["signed_in"])

        sync_res = self.client.post("/api/calendar/sync")
        self.assertEqual(sync_res.status_code, 401)
        self.assertIn("Sign-in required", sync_res.data.decode("utf-8"))

    def test_oauth_url_requests_minimal_calendar_scope(self):
        with patch.dict(
            os.environ,
            {
                "GOOGLE_CLIENT_ID": "test-client-id",
                "GOOGLE_CLIENT_SECRET": "test-secret",
            },
        ):
            res = self.client.get("/auth/google/login")
            self.assertEqual(res.status_code, 302)
            loc = res.headers["Location"]
            self.assertIn("accounts.google.com/o/oauth2/v2/auth", loc)
            self.assertIn("calendar.events", loc)

    def test_signed_in_sync_creates_updates_and_deletes_without_duplicates(self):
        db.add_subscription("Netflix", 54000, "Hiburan", "Bulanan", "2026-12-10")
        sub_id = db.get_all_subscriptions()[0]["id"]

        with self.client.session_transaction() as sess:
            auth.set_signed_in_session(
                sess, {"access_token": "tok-123", "expires_in": 3600}
            )

        calls = []

        def fake_calendar_request(method, url, access_token, payload=None):
            calls.append((method, url, payload))
            if method == "POST":
                return {"id": "evt-abc-1"}
            if method == "PUT":
                return {"id": "evt-abc-1"}
            return {}

        with patch.object(calendar_sync, "_calendar_request", side_effect=fake_calendar_request):
            # 1. Initial sync -> POST creates event and stores google_event_id
            res = self.client.post("/api/calendar/sync")
            self.assertEqual(res.status_code, 200)
            data = json.loads(res.data.decode("utf-8"))
            self.assertEqual(data["synced"], 1)

            sub = db.get_subscription_by_id(sub_id)
            self.assertEqual(sub["google_event_id"], "evt-abc-1")
            self.assertEqual(sub["sync_status"], "Synced")

            # 2. Second sync -> PUT updates existing eventId (no duplicate POST)
            self.client.post(f"/api/calendar/sync/{sub_id}")
            self.assertEqual(calls[-1][0], "PUT")
            self.assertIn("evt-abc-1", calls[-1][1])

            # 3. Archive -> DELETE removes Google Calendar event
            self.client.post(f"/archive/{sub_id}")
            self.assertEqual(calls[-1][0], "DELETE")

    def test_sync_handles_offline_gracefully(self):
        db.add_subscription("Spotify", 54990, "Musik", "Bulanan", "2026-12-12")
        sub_id = db.get_all_subscriptions()[0]["id"]

        with self.client.session_transaction() as sess:
            auth.set_signed_in_session(
                sess, {"access_token": "tok-123", "expires_in": 3600}
            )

        with patch.object(
            calendar_sync,
            "_calendar_request",
            side_effect=urllib.error.URLError("offline"),
        ):
            res = self.client.post("/api/calendar/sync")
            self.assertEqual(res.status_code, 200)
            data = json.loads(res.data.decode("utf-8"))
            self.assertEqual(data["offline"], 1)
            self.assertEqual(db.get_subscription_by_id(sub_id)["sync_status"], "Offline")

    def test_switch_to_guest_preserves_local_subscriptions(self):
        db.add_subscription("iCloud", 15000, "Cloud", "Bulanan", "2026-12-15")
        sub_id = db.get_all_subscriptions()[0]["id"]
        db.update_sync_state(sub_id, "evt-99", "Synced")

        with self.client.session_transaction() as sess:
            auth.set_signed_in_session(
                sess, {"access_token": "tok-123", "expires_in": 3600}
            )

        res = self.client.post("/auth/guest", json={"clear_data": False})
        self.assertEqual(res.status_code, 200)
        subs = db.get_all_subscriptions()
        self.assertEqual(len(subs), 1)
        self.assertEqual(subs[0]["sync_status"], "Local Only")
        self.assertIsNone(subs[0]["google_event_id"])

    def test_ui_contains_auth_themes_notifications_and_privacy(self):
        db.add_subscription("Notion", 10, "Produktivitas", "Bulanan", "2026-12-05", currency="USD")
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        html = res.data.decode("utf-8")

        for expected in [
            "Continue as Guest",
            "Sign in with Google",
            "Sign-in required for Google Calendar sync",
            "data-accent-set=\"blue\"",
            "data-accent-set=\"pink\"",
            "data-accent-set=\"yellow\"",
            "notif-panel",
            "notifications.js",
            "Guest Mode (Local-Only):",
            "Signed-In Mode (Google Calendar Sync):",
            "Google OAuth Setup Required",
            "http://127.0.0.1:5000/auth/google/callback",
        ]:
            self.assertIn(expected, html)
        self.assertNotIn("data-accent-set=\"green\"", html)

    def test_load_env_file_reads_credentials(self):
        env_path = os.path.join(self.tmp_dir.name, ".env")
        with open(env_path, "w", encoding="utf-8") as fh:
            fh.write('GOOGLE_CLIENT_ID="env-client-123"\nGOOGLE_CLIENT_SECRET=env-secret-456\n')

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GOOGLE_CLIENT_ID", None)
            os.environ.pop("GOOGLE_CLIENT_SECRET", None)
            auth.load_env_file(env_path)
            self.assertEqual(os.environ.get("GOOGLE_CLIENT_ID"), "env-client-123")
            self.assertEqual(os.environ.get("GOOGLE_CLIENT_SECRET"), "env-secret-456")
            self.assertTrue(auth.is_oauth_configured())


if __name__ == "__main__":
    unittest.main()
