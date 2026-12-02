"""
calendar_sync.py — Sinkronisasi langganan ke Google Calendar (primary).

Hanya aktif saat Signed-In Mode. Menyimpan `eventId` di database agar
edit/hapus memperbarui atau menghapus event yang sudah ada tanpa duplikasi.
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

CALENDAR_API_BASE = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


def build_event_payload(sub):
    """Membentuk payload event Google Calendar untuk 1 langganan (all-day event)."""
    start_str = str(sub.get("next_billing_date") or "")[:10]
    start_dt = date.fromisoformat(start_str)
    end_str = (start_dt + timedelta(days=1)).isoformat()

    currency = sub.get("currency") or "IDR"
    price = sub.get("price") or 0
    cycle = sub.get("billing_cycle") or "Bulanan"
    category = sub.get("category") or "Lainnya"

    return {
        "summary": f"SubTrack: {sub['name']} ({currency} {price})",
        "description": f"Tagihan {cycle} • Kategori: {category} • Dikelola oleh SubTrack.",
        "start": {"date": start_str},
        "end": {"date": end_str},
        "reminders": {
            "useDefault": False,
            "overrides": [
                {"method": "popup", "minutes": 24 * 60 * 3},
                {"method": "popup", "minutes": 24 * 60},
                {"method": "popup", "minutes": 0},
            ],
        },
    }


def _calendar_request(method, url, access_token, payload=None):
    """Menjalankan request HTTP ke Google Calendar API v3."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Authorization": f"Bearer {access_token}"}
    if data is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def sync_subscription(sub, access_token, db_module):
    """
    Menyinkronkan 1 langganan ke Google Calendar `primary`.
    - Jika `google_event_id` sudah ada -> PATCH/PUT update event tersebut.
    - Jika belum ada (atau 404 karena dihapus di Google Calendar) -> POST buat baru.
    Mengembalikan tuple (sync_status, google_event_id).
    """
    if not access_token:
        return ("Local Only", sub.get("google_event_id"))

    try:
        payload = build_event_payload(sub)
    except ValueError:
        db_module.update_sync_state(sub["id"], sub.get("google_event_id"), "Sync Failed")
        return ("Sync Failed", sub.get("google_event_id"))

    event_id = sub.get("google_event_id")
    try:
        if event_id:
            url = f"{CALENDAR_API_BASE}/{urllib.parse.quote(event_id)}"
            try:
                res = _calendar_request("PUT", url, access_token, payload)
                new_id = res.get("id") or event_id
                db_module.update_sync_state(sub["id"], new_id, "Synced")
                return ("Synced", new_id)
            except urllib.error.HTTPError as err:
                if err.code != 404:
                    raise
                # Jika event sudah tidak ada di Google Calendar, buat ulang
        res = _calendar_request("POST", CALENDAR_API_BASE, access_token, payload)
        new_id = res.get("id")
        db_module.update_sync_state(sub["id"], new_id, "Synced")
        return ("Synced", new_id)
    except urllib.error.URLError:
        db_module.update_sync_state(sub["id"], event_id, "Offline")
        return ("Offline", event_id)
    except (urllib.error.HTTPError, TimeoutError, OSError, ValueError):
        db_module.update_sync_state(sub["id"], event_id, "Sync Failed")
        return ("Sync Failed", event_id)


def delete_calendar_event(sub, access_token, db_module):
    """Menghapus event Google Calendar terkait saat langganan diarsipkan/dihapus."""
    event_id = sub.get("google_event_id")
    if not access_token or not event_id:
        return "Local Only"

    url = f"{CALENDAR_API_BASE}/{urllib.parse.quote(event_id)}"
    try:
        _calendar_request("DELETE", url, access_token)
        db_module.update_sync_state(sub["id"], None, "Local Only")
        return "Local Only"
    except urllib.error.HTTPError as err:
        if err.code in (404, 410):
            db_module.update_sync_state(sub["id"], None, "Local Only")
            return "Local Only"
        db_module.update_sync_state(sub["id"], event_id, "Sync Failed")
        return "Sync Failed"
    except (urllib.error.URLError, TimeoutError, OSError):
        db_module.update_sync_state(sub["id"], event_id, "Offline")
        return "Offline"


def sync_all_subscriptions(access_token, db_module):
    """Menyinkronkan seluruh langganan aktif ke Google Calendar `primary`."""
    subs = db_module.get_all_subscriptions()
    synced = 0
    failed = 0
    offline = 0
    results = []

    for sub in subs:
        status, event_id = sync_subscription(sub, access_token, db_module)
        if status == "Synced":
            synced += 1
        elif status == "Offline":
            offline += 1
        else:
            failed += 1
        results.append({"id": sub["id"], "status": status, "event_id": event_id})

    return {
        "total": len(subs),
        "synced": synced,
        "offline": offline,
        "failed": failed,
        "results": results,
    }
