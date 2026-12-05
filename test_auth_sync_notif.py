"""
Unit & integration tests untuk:
- Auth & Mode Menu (Guest Mode vs. Signed-In Mode + minimal calendar.events scope)
- Google Calendar Sync (Signed-In only, eventId deduplication, cleanup on archive)
- Fernet OAuth token encryption & corrupted-token fallback
- Payment Notification API (sync, mark read, bulk dismiss) & UI
Jalankan dengan: python -m unittest test_auth_sync_notif.py -v
"""

import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from unittest.mock import patch

import app as flask_app
import database as db
import gcal_service as gcal


class _FakeCredentials:
    def __init__(self, info, valid=True, expired=False, refresh_token="ref-1"):
        self._info = dict(info)
        self.valid = valid
        self.expired = expired
        self.refresh_token = refresh_token

    def refresh(self, _request):
        self._info["token"] = "refreshed-tok"
        self.expired = False
        self.valid = True

    def to_json(self):
        return json.dumps(self._info)


class TestAuthSyncAndNotifications(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.orig_db = db.DB_PATH
        db.DB_PATH = os.path.join(self.tmp_dir.name, "test_auth_sync.db")
        db.init_db()
        flask_app.app.config["TESTING"] = True
        self.client = flask_app.app.test_client()

    def tearDown(self):
        db.DB_PATH = self.orig_db
        self.tmp_dir.cleanup()

    def test_guest_mode_locks_calendar_sync(self):
        # Unauthenticated API call -> 401
        unauth_sync = self.client.post("/api/calendar/sync")
        self.assertEqual(unauth_sync.status_code, 401)

        # Enter Guest Mode
        guest_res = self.client.post("/auth/guest", json={})
        self.assertEqual(guest_res.status_code, 200)
        self.assertEqual(guest_res.get_json()["mode"], "guest")

        # Guest cannot use Google Calendar sync -> 403
        sync_res = self.client.post("/api/calendar/sync")
        self.assertEqual(sync_res.status_code, 403)
        data = sync_res.get_json()
        self.assertFalse(data["ok"])
        self.assertTrue(data["requires_google_auth"])

    def test_connect_calendar_requests_minimal_calendar_scope(self):
        fake_client_json = json.dumps(
            {
                "web": {
                    "client_id": "test-client-id.apps.googleusercontent.com",
                    "client_secret": "test-client-secret",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            }
        )
        with patch.dict(os.environ, {"GOOGLE_CREDENTIALS_JSON": fake_client_json}, clear=False):
            res = self.client.get("/connect-calendar")
            self.assertEqual(res.status_code, 302)
            loc = res.headers["Location"]
            self.assertIn("accounts.google.com/o/oauth2/auth", loc)
            self.assertIn("calendar.events", loc)
            self.assertIn("oauth2callback", loc)

    def test_signed_in_sync_creates_updates_and_deletes_without_duplicates(self):
        user_email = "alice@example.com"
        db.add_subscription(user_email, "Netflix", 54000, "Hiburan", "Bulanan", "2026-12-10")
        sub_id = db.get_all_subscriptions(user_email)[0]["id"]

        with flask_app.app.app_context():
            encrypted_tok = gcal._encrypt_token({"token": "tok-123", "refresh_token": "ref-1"})

        with self.client.session_transaction() as sess:
            sess["gcal_token"] = encrypted_tok
            sess["user"] = {"email": user_email, "name": "Alice"}

        calls = []

        def fake_create(name, price, category, billing_cycle, next_billing_date, currency="IDR"):
            calls.append(("CREATE", name, currency))
            return "evt-abc-1"

        def fake_update(event_id, name, price, category, billing_cycle, next_billing_date, currency="IDR"):
            calls.append(("UPDATE", event_id, name))
            return True

        def fake_delete(event_id):
            calls.append(("DELETE", event_id))
            return True

        with patch.object(
            gcal.Credentials,
            "from_authorized_user_info",
            side_effect=lambda info, scopes: _FakeCredentials(info),
        ), patch.object(gcal, "create_calendar_event", side_effect=fake_create), patch.object(
            gcal, "update_calendar_event", side_effect=fake_update
        ), patch.object(gcal, "delete_calendar_event", side_effect=fake_delete):
            # 1. Initial sync -> creates event and stores gcal_event_id
            res = self.client.post("/api/calendar/sync")
            self.assertEqual(res.status_code, 200)
            data = res.get_json()
            self.assertTrue(data["ok"])
            self.assertEqual(data["synced"], 1)

            sub = db.get_subscription_by_id(sub_id, user_email)
            self.assertEqual(sub["gcal_event_id"], "evt-abc-1")
            self.assertEqual(sub["sync_status"], "Synced")
            self.assertEqual(calls[-1][0], "CREATE")

            # 2. Second sync -> updates existing gcal_event_id (no duplicate create)
            res2 = self.client.post("/api/calendar/sync")
            self.assertEqual(res2.status_code, 200)
            self.assertEqual(calls[-1], ("UPDATE", "evt-abc-1", "Netflix"))

            # 3. Archive -> deletes Google Calendar event and clears gcal_event_id
            self.client.post(f"/archive/{sub_id}")
            self.assertEqual(calls[-1], ("DELETE", "evt-abc-1"))
            archived = db.get_subscription_by_id(sub_id, user_email)
            self.assertIsNone(archived["gcal_event_id"])

    def test_corrupted_encrypted_token_falls_back_cleanly(self):
        with self.client.session_transaction() as sess:
            sess["gcal_token"] = "corrupted-invalid-fernet-token"
            sess["user"] = {"email": "alice@example.com", "name": "Alice"}

        res = self.client.get("/")
        self.assertEqual(res.status_code, 302)
        self.assertIn("/login", res.headers["Location"])
        with self.client.session_transaction() as sess:
            self.assertNotIn("gcal_token", sess)

    def test_notifications_api_read_and_bulk_dismiss(self):
        self.client.post("/auth/guest")
        guest_email = gcal.GUEST_USER["email"]
        due_3 = (date.today() + timedelta(days=3)).isoformat()
        db.add_subscription(guest_email, "Spotify", 54990, "Musik", "Bulanan", due_3)

        res = self.client.get("/api/notifications")
        self.assertEqual(res.status_code, 200)
        notifs = res.get_json()["notifications"]
        self.assertEqual(len(notifs), 1)
        nid = notifs[0]["id"]

        read_res = self.client.post(f"/api/notifications/{nid}/read")
        self.assertEqual(read_res.status_code, 200)
        self.assertEqual(read_res.get_json()["updated_count"], 1)

        dismiss_res = self.client.post("/api/notifications/bulk-dismiss", json={"ids": [nid]})
        self.assertEqual(dismiss_res.status_code, 200)
        self.assertEqual(dismiss_res.get_json()["updated_count"], 1)

        after = self.client.get("/api/notifications").get_json()["notifications"]
        self.assertEqual(len(after), 0)

    def test_notifications_refresh_on_edit_same_due_date(self):
        self.client.post("/auth/guest")
        guest_email = gcal.GUEST_USER["email"]
        due_3 = (date.today() + timedelta(days=3)).isoformat()
        sub_id = db.add_subscription(guest_email, "Netflix", 54000, "Hiburan", "Bulanan", due_3)

        first = self.client.get("/api/notifications").get_json()["notifications"]
        self.assertEqual(len(first), 1)
        self.assertIn("Netflix (Rp 54.000)", first[0]["message"])

        self.client.post(
            f"/edit/{sub_id}",
            data={
                "name": "Netflix 4K",
                "price": "186000",
                "currency": "IDR",
                "category": "Hiburan",
                "billing_cycle": "Bulanan",
                "next_billing_date": due_3,
            },
        )
        refreshed = self.client.get("/api/notifications").get_json()["notifications"]
        self.assertEqual(len(refreshed), 1)
        self.assertEqual(refreshed[0]["name"], "Netflix 4K")
        self.assertIn("Netflix 4K (Rp 186.000)", refreshed[0]["message"])

    def test_sync_updates_failed_and_recovers_to_synced(self):
        user_email = "alice@example.com"
        sub_id = db.add_subscription(
            user_email, "Spotify", 54990, "Musik", "Bulanan", "2026-12-10", gcal_event_id="evt-1"
        )
        with flask_app.app.app_context():
            encrypted_tok = gcal._encrypt_token({"token": "tok-123", "refresh_token": "ref-1"})
        with self.client.session_transaction() as sess:
            sess["gcal_token"] = encrypted_tok
            sess["user"] = {"email": user_email, "name": "Alice"}

        with patch.object(
            gcal.Credentials,
            "from_authorized_user_info",
            side_effect=lambda info, scopes: _FakeCredentials(info),
        ), patch.object(gcal, "update_calendar_event", side_effect=RuntimeError("network")):
            res_fail = self.client.post("/api/calendar/sync")
            self.assertEqual(res_fail.status_code, 200)
            self.assertEqual(res_fail.get_json()["synced"], 0)
            self.assertEqual(db.get_subscription_by_id(sub_id, user_email)["sync_status"], "Sync Failed")

        with patch.object(
            gcal.Credentials,
            "from_authorized_user_info",
            side_effect=lambda info, scopes: _FakeCredentials(info),
        ), patch.object(gcal, "update_calendar_event", return_value=True):
            res_ok = self.client.post("/api/calendar/sync")
            self.assertEqual(res_ok.status_code, 200)
            self.assertEqual(res_ok.get_json()["synced"], 1)
            self.assertEqual(db.get_subscription_by_id(sub_id, user_email)["sync_status"], "Synced")

    def test_oauth_callback_rejects_missing_or_mismatched_state_and_cleans_session(self):
        with self.client.session_transaction() as sess:
            sess["oauth_state"] = "expected-state"
            sess["code_verifier"] = "secret-verifier"

        with patch.object(gcal, "is_configured", return_value=True), patch.object(
            gcal, "save_token_from_callback"
        ) as mock_save:
            res = self.client.get("/oauth2callback?code=abc&state=wrong-state")
            self.assertEqual(res.status_code, 302)
            mock_save.assert_not_called()

        with self.client.session_transaction() as sess:
            self.assertNotIn("oauth_state", sess)
            self.assertNotIn("code_verifier", sess)

    def test_logout_preserves_language(self):
        self.client.post("/auth/guest")
        self.client.post("/api/language", json={"lang": "en"})
        self.client.post("/api/display-currency", json={"currency": "USD"})
        res = self.client.post("/logout")
        self.assertEqual(res.status_code, 302)
        with self.client.session_transaction() as sess:
            self.assertEqual(sess.get("lang"), "en")
            self.assertEqual(sess.get("display_currency"), "USD")
            self.assertNotIn("is_guest", sess)

    def test_ui_contains_auth_themes_notifications_and_privacy(self):
        self.client.post("/auth/guest")
        self.client.post("/api/language", json={"lang": "en"})
        guest_email = gcal.GUEST_USER["email"]
        db.add_subscription(guest_email, "Notion", 10, "Produktivitas", "Bulanan", "2026-12-05", currency="USD")

        with patch.object(gcal, "is_configured", return_value=False):
            res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        html = res.data.decode("utf-8")

        for expected in [
            "Continue as Guest",
            "Sign in with Google",
            "Sign-in required for Google Calendar sync",
            'data-accent-set="blue"',
            'data-accent-set="pink"',
            'data-accent-set="yellow"',
            "notif-panel",
            "notifications.js",
            "Guest Mode (Local-Only):",
            "Signed-In Mode (Google Calendar Sync):",
            "Google OAuth Setup Required",
            "http://127.0.0.1:5000/oauth2callback",
            "credentials.json",
        ]:
            self.assertIn(expected, html)

        # Indonesian language localizes drawer sections too
        self.client.post("/api/language", json={"lang": "id"})
        with patch.object(gcal, "is_configured", return_value=False):
            html_id = self.client.get("/").data.decode("utf-8")
        self.assertIn("Akun &amp; Mode Sinkronisasi", html_id)
        self.assertIn("Kebijakan Privasi", html_id)

    def test_notifications_respect_display_currency(self):
        self.client.post("/auth/guest")
        guest_email = gcal.GUEST_USER["email"]
        due_3 = (date.today() + timedelta(days=3)).isoformat()
        db.add_subscription(guest_email, "Spotify", 181000, "Musik", "Bulanan", due_3, currency="IDR")
        self.client.post("/api/display-currency", json={"currency": "USD"})

        notifs = self.client.get("/api/notifications").get_json()["notifications"]
        self.assertEqual(len(notifs), 1)
        self.assertIn("Spotify ($10.00)", notifs[0]["message"])

    def test_notifications_include_overdue_and_day_2(self):
        self.client.post("/auth/guest")
        guest_email = gcal.GUEST_USER["email"]
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        due_2 = (date.today() + timedelta(days=2)).isoformat()
        db.add_subscription(guest_email, "LateSub", 50000, "Cloud", "Bulanan", yesterday)
        db.add_subscription(guest_email, "SoonSub", 60000, "Musik", "Bulanan", due_2)

        notifs = self.client.get("/api/notifications").get_json()["notifications"]
        milestones = {n["name"]: n["milestone"] for n in notifs}
        self.assertEqual(milestones, {"LateSub": "overdue", "SoonSub": "day_2"})

    def test_edit_and_restore_recreate_missing_gcal_event(self):
        user_email = "alice@example.com"
        sub_id = db.add_subscription(
            user_email, "Netflix", 54000, "Hiburan", "Bulanan", "2026-12-10", gcal_event_id=None, sync_status="Sync Failed"
        )
        with flask_app.app.app_context():
            encrypted_tok = gcal._encrypt_token({"token": "tok-123", "refresh_token": "ref-1"})
        with self.client.session_transaction() as sess:
            sess["gcal_token"] = encrypted_tok
            sess["user"] = {"email": user_email, "name": "Alice"}

        created = []

        def fake_create(name, price, category, billing_cycle, next_billing_date, currency="IDR"):
            evt = f"evt-{len(created) + 1}"
            created.append((evt, name, next_billing_date))
            return evt

        with patch.object(
            gcal.Credentials,
            "from_authorized_user_info",
            side_effect=lambda info, scopes: _FakeCredentials(info),
        ), patch.object(gcal, "create_calendar_event", side_effect=fake_create), patch.object(
            gcal, "delete_calendar_event", return_value=True
        ):
            # Editing an item with missing gcal_event_id creates it
            self.client.post(
                f"/edit/{sub_id}",
                data={
                    "name": "Netflix HD",
                    "price": "120000",
                    "currency": "IDR",
                    "category": "Hiburan",
                    "billing_cycle": "Bulanan",
                    "next_billing_date": "2026-12-15",
                },
            )
            sub_after_edit = db.get_subscription_by_id(sub_id, user_email)
            self.assertEqual(sub_after_edit["gcal_event_id"], "evt-1")
            self.assertEqual(sub_after_edit["sync_status"], "Synced")

            # Archive clears event, restore recreates it
            self.client.post(f"/archive/{sub_id}")
            self.assertIsNone(db.get_subscription_by_id(sub_id, user_email)["gcal_event_id"])
            self.client.post(f"/history/restore/{sub_id}")
            sub_after_restore = db.get_subscription_by_id(sub_id, user_email)
            self.assertEqual(sub_after_restore["gcal_event_id"], "evt-2")
            self.assertEqual(sub_after_restore["sync_status"], "Synced")


if __name__ == "__main__":
    unittest.main()
