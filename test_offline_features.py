"""
Unit & integration tests untuk fitur offline-first:
- Batch archive/delete & Selection/Reset UI
- Offline JSON backup & restore
- Local CSV/JSON report export
- Preferences side panel (Language, Display currency, Light/Dark Mode, Privacy Policy) & 30-day billing timeline
- Mark paid cycle advancement, inactive-row edit/archive guards, validation, open-redirect guard, security headers & IDOR isolation
Jalankan dengan: python -m unittest test_offline_features.py -v
"""

from datetime import date, timedelta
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

    def test_ui_renders_controls_preferences_and_timeline(self):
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
        self.assertIn("timeline-section", html)
        self.assertIn("tl-track", html)
        self.assertNotIn("calendar-panel", html)
        # Server-side IDR conversion (10 USD * 18100 = 181.000) + subtle original amount
        self.assertIn("181.000", html)
        self.assertIn("$10.00", html)

        # Login page has a non-empty heading
        self.client.post("/logout")
        res_login = self.client.get("/login")
        self.assertEqual(res_login.status_code, 200)
        login_html = res_login.data.decode("utf-8")
        self.assertIn("Track every recurring charge.", login_html)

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

    def test_display_currency_api_and_rendering(self):
        # Invalid currency returns 400
        res_bad = self.client.post("/api/display-currency", json={"currency": "BTC"})
        self.assertEqual(res_bad.status_code, 400)

        # Open-redirect guard on non-JSON form POST
        res_ext = self.client.post(
            "/api/display-currency",
            data={"currency": "USD"},
            headers={"Referer": "https://evil.example/phish"},
        )
        self.assertEqual(res_ext.status_code, 302)
        self.assertEqual(res_ext.headers["Location"], "/")

        res_local = self.client.post(
            "/api/display-currency",
            data={"currency": "JPY"},
            headers={"Referer": "http://localhost/history"},
        )
        self.assertEqual(res_local.status_code, 302)
        self.assertEqual(res_local.headers["Location"], "/history")

        # Switch to USD via JSON API
        res_ok = self.client.post("/api/display-currency", json={"currency": "usd"})
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.get_json(), {"ok": True, "currency": "USD"})

        # Only native USD subscription: no fx-note, no original currency subtitle
        usd_id = db.add_subscription(self.user_email, "ChatGPT", 10, "Produktivitas", "Bulanan", "2026-12-10", currency="USD")
        html_usd_only = self.client.get("/").data.decode("utf-8")
        self.assertIn('data-currency="USD"', html_usd_only)
        self.assertIn('data-currency-set="USD"', html_usd_only)
        self.assertIn('<span class="cur-prefix">$</span><span class="cur-digits">10.00</span>', html_usd_only)
        self.assertNotIn("sub-row__orig", html_usd_only)
        self.assertIn('id="fx-note" hidden', html_usd_only)

        # Add an IDR subscription (Rp 181.000 == $10.00 at 18,100 rate): total becomes $20.00, fx-note shown, IDR orig shown
        idr_id = db.add_subscription(self.user_email, "Spotify", 181000, "Musik", "Bulanan", "2026-12-12", currency="IDR")
        html_mixed = self.client.get("/").data.decode("utf-8")
        self.assertIn('<span class="cur-prefix">$</span><span class="cur-digits">20.00</span>', html_mixed)
        self.assertIn('<span class="sub-row__orig">Rp 181.000</span>', html_mixed)
        self.assertNotIn('id="fx-note" hidden', html_mixed)

        # Verify History and Trash respect display currency too
        db.archive_subscription(idr_id, self.user_email)
        html_hist = self.client.get("/history").data.decode("utf-8")
        self.assertIn('<span class="cur-prefix">$</span><span class="cur-digits">10.00</span>', html_hist)
        self.assertIn('<span class="sub-row__orig">Rp 181.000</span>', html_hist)

        self.client.post(f"/delete/{usd_id}")
        html_trash = self.client.get("/trash").data.decode("utf-8")
        self.assertIn('<span class="cur-prefix">$</span><span class="cur-digits">10.00</span>', html_trash)
        self.assertNotIn("sub-row__orig", html_trash)

        # Verify JPY zero-decimal comma grouping
        self.client.post("/api/display-currency", json={"currency": "JPY"})
        db.add_subscription(self.user_email, "Anime", 1500, "Hiburan", "Bulanan", "2026-12-15", currency="JPY")
        html_jpy = self.client.get("/").data.decode("utf-8")
        self.assertIn('data-currency="JPY"', html_jpy)
        self.assertIn('<span class="cur-prefix">¥</span><span class="cur-digits">1,500</span>', html_jpy)
        self.assertNotIn("sub-row__orig", html_jpy)

    def test_security_headers_present_on_html_and_api(self):
        for res in (self.client.get("/"), self.client.get("/api/subscriptions")):
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(res.headers.get("X-Frame-Options"), "SAMEORIGIN")
            self.assertEqual(res.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")

    def test_idor_isolation_blocks_modifying_other_users_records(self):
        victim = "victim@example.com"
        active_id = db.add_subscription(victim, "Victim Active", 50000, "Hiburan", "Bulanan", "2026-12-10")
        archived_id = db.add_subscription(victim, "Victim Archived", 60000, "Musik", "Bulanan", "2026-12-11")
        db.archive_subscription(archived_id, victim)
        trashed_id = db.add_subscription(victim, "Victim Trashed", 70000, "Cloud", "Bulanan", "2026-12-12")
        db.move_to_trash(trashed_id, victim)

        # Create a notification owned by victim
        db.sync_notifications_for_user(
            victim,
            [db.get_subscription_by_id(active_id, victim)],
            today_date=date(2026, 12, 10),
        )
        victim_notifs = db.get_notifications(victim)
        self.assertEqual(len(victim_notifs), 1)
        victim_notif_id = victim_notifs[0]["id"]

        # Attacker (self.user_email) tries every single/batch route against victim's IDs
        self.assertEqual(self.client.get(f"/edit/{active_id}").status_code, 404)
        self.assertEqual(
            self.client.post(
                f"/edit/{active_id}",
                data={
                    "name": "Hacked",
                    "price": "1",
                    "currency": "IDR",
                    "category": "Lainnya",
                    "billing_cycle": "Bulanan",
                    "next_billing_date": "2026-12-10",
                },
            ).status_code,
            404,
        )
        self.client.post(f"/archive/{active_id}")
        self.client.post("/batch/archive", data={"ids": [str(active_id)]})
        self.client.post(f"/delete/{active_id}")
        self.client.post("/batch/delete", data={"ids": [str(active_id)]})
        self.client.post(f"/history/restore/{archived_id}")
        self.client.post("/history/batch-restore", data={"ids": [str(archived_id)]})
        self.client.post(f"/trash/restore/{trashed_id}")
        self.client.post("/trash/batch-restore", data={"ids": [str(trashed_id)]})
        self.client.post(f"/trash/delete/{trashed_id}")
        self.client.post("/trash/empty")
        res_read = self.client.post(f"/api/notifications/{victim_notif_id}/read")
        self.assertEqual(res_read.get_json()["updated_count"], 0)
        res_dismiss = self.client.post("/api/notifications/bulk-dismiss", json={"ids": [victim_notif_id]})
        self.assertEqual(res_dismiss.get_json()["updated_count"], 0)

        # Confirm all victim records and notifications remain untouched
        v_active = db.get_subscription_by_id(active_id, victim)
        self.assertIsNotNone(v_active)
        self.assertEqual(v_active["name"], "Victim Active")
        self.assertEqual(v_active["status"], "active")
        self.assertEqual(db.get_subscription_by_id(archived_id, victim)["status"], "archived")
        self.assertEqual(db.get_subscription_by_id(trashed_id, victim)["status"], "trashed")
        v_notifs_after = db.get_notifications(victim)
        self.assertEqual(len(v_notifs_after), 1)
        self.assertEqual(v_notifs_after[0]["is_read"], 0)
        self.assertEqual(v_notifs_after[0]["is_dismissed"], 0)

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
    def test_jpy_formatting_uses_commas_everywhere(self):
        self.assertEqual(flask_app.format_currency(1500, "JPY"), "¥1,500")
        self.assertEqual(gcal._format_event_price(1500, "JPY"), "¥1,500")
        self.assertEqual(flask_app.format_currency(54000, "IDR"), "Rp 54.000")
        self.assertEqual(gcal._format_event_price(54000, "IDR"), "Rp 54.000")

    def test_restore_sanitizes_billing_cycle_and_optional_dates(self):
        payload = {
            "subscriptions": [
                {
                    "name": "WeirdBackup",
                    "price": 50000,
                    "currency": "IDR",
                    "category": "Cloud",
                    "billing_cycle": "WeeklyInvalid",
                    "next_billing_date": "2026-12-20",
                    "status": "trashed",
                    "ended_at": "not-a-date",
                    "deleted_at": "invalid-date",
                },
                {
                    "name": "ValidArchived",
                    "price": 10,
                    "currency": "USD",
                    "category": "Cloud",
                    "billing_cycle": "Yearly",
                    "next_billing_date": "2027-01-15",
                    "status": "archived",
                    "ended_at": "2026-11-30",
                    "deleted_at": None,
                },
            ]
        }
        res = self.client.post("/api/restore", json=payload)
        self.assertEqual(res.status_code, 200)
        recs = {r["name"]: r for r in db.get_all_user_records(self.user_email)}
        self.assertEqual(recs["WeirdBackup"]["billing_cycle"], "Bulanan")
        self.assertIsNone(recs["WeirdBackup"]["ended_at"])
        self.assertIsNone(recs["WeirdBackup"]["deleted_at"])
        self.assertEqual(recs["ValidArchived"]["billing_cycle"], "Yearly")
        self.assertEqual(recs["ValidArchived"]["ended_at"], "2026-11-30")

    def test_mark_paid_advances_cycle_clears_notifs_and_enforces_idor(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        due_today = date.today().isoformat()
        future_date = (date.today() + timedelta(days=10)).isoformat()

        overdue_id = db.add_subscription(self.user_email, "OverdueNet", 54000, "Hiburan", "Bulanan", yesterday)
        today_id = db.add_subscription(self.user_email, "TodaySpot", 55000, "Musik", "Bulanan", due_today)
        future_id = db.add_subscription(self.user_email, "FutureCloud", 15000, "Cloud", "Bulanan", future_date)

        # Trigger overdue & due-today notifications before marking paid
        notifs_before = self.client.get("/api/notifications").get_json()["notifications"]
        self.assertEqual(len(notifs_before), 2)
        self.assertEqual({n["milestone"] for n in notifs_before}, {"overdue", "due_today"})

        # Dashboard shows Mark paid button for overdue & due-today rows, NOT future rows
        dash_html = self.client.get("/").data.decode("utf-8")
        self.assertIn(f'/mark-paid/{overdue_id}', dash_html)
        self.assertIn(f'/mark-paid/{today_id}', dash_html)
        self.assertNotIn(f'/mark-paid/{future_id}', dash_html)

        # Add form renders the past-date helper elements
        add_html = self.client.get("/add").data.decode("utf-8")
        self.assertIn('id="past-date-hint"', add_html)
        self.assertIn('id="past-date-advance-btn"', add_html)

        # Mark overdue & due-today as paid
        res1 = self.client.post(f"/mark-paid/{overdue_id}")
        self.assertEqual(res1.status_code, 302)
        updated_overdue = db.get_subscription_by_id(overdue_id, self.user_email)
        self.assertGreater(updated_overdue["next_billing_date"], date.today().isoformat())

        res2 = self.client.post(f"/mark-paid/{today_id}", json={})
        self.assertEqual(res2.status_code, 200)
        self.assertTrue(res2.get_json()["ok"])
        self.assertGreater(res2.get_json()["next_billing_date"], date.today().isoformat())
        # Old due-today notification cleared immediately
        self.assertEqual(len(db.get_notifications(self.user_email)), 0)

        # IDOR: cannot mark another user's subscription paid
        victim_id = db.add_subscription("victim@example.com", "VictimSub", 50000, "Cloud", "Bulanan", yesterday)
        res_idor = self.client.post(f"/mark-paid/{victim_id}")
        self.assertEqual(res_idor.status_code, 404)
        self.assertEqual(db.get_subscription_by_id(victim_id, "victim@example.com")["next_billing_date"], yesterday)

    def test_inactive_edit_blocked_and_archive_ignores_trashed(self):
        archived_id = db.add_subscription(self.user_email, "ArchSub", 50000, "Cloud", "Bulanan", "2026-12-20")
        db.archive_subscription(archived_id, self.user_email)
        trashed_id = db.add_subscription(self.user_email, "TrashSub", 60000, "Cloud", "Bulanan", "2026-12-21")
        db.move_to_trash(trashed_id, self.user_email)

        self.assertEqual(self.client.get(f"/edit/{archived_id}").status_code, 404)
        self.assertEqual(self.client.get(f"/edit/{trashed_id}").status_code, 404)
        self.assertEqual(
            self.client.post(
                f"/edit/{trashed_id}",
                data={
                    "name": "Mutated",
                    "price": "10",
                    "currency": "IDR",
                    "category": "Cloud",
                    "billing_cycle": "Bulanan",
                    "next_billing_date": "2026-12-21",
                },
            ).status_code,
            404,
        )

        # Archiving an already-trashed item is a no-op
        self.client.post(f"/archive/{trashed_id}")
        self.assertEqual(db.get_subscription_by_id(trashed_id, self.user_email)["status"], "trashed")

    def test_add_form_defaults_to_display_currency_and_exposes_rates(self):
        self.client.post("/api/display-currency", json={"currency": "EUR"})
        html = self.client.get("/add").data.decode("utf-8")
        self.assertIn('data-rates=', html)
        self.assertIn('value="EUR" data-short="EUR" selected', html)


if __name__ == "__main__":
    unittest.main()
