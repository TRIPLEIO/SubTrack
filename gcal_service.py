import base64
import hashlib
import json
import os
from datetime import datetime, timedelta
from cryptography.fernet import Fernet, InvalidToken
from flask import current_app, has_app_context, session
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

# Izinkan HTTP hanya saat tes lokal (di server online otomatis pakai HTTPS)
if not os.environ.get("RENDER") and not os.environ.get("PYTHONANYWHERE_DOMAIN"):
    os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"

# Mencegah error jika Google mengembalikan urutan scope yang sedikit berbeda
os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"

DEFAULT_DEV_SECRET_KEY = "subtrack-dev-secret-key"

SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/calendar.events",
]
CREDENTIALS_FILE = "credentials.json"
GUEST_USER = {
    "email": "guest@subtrack.local",
    "name": "Guest",
    "is_guest": True,
}


def _get_secret_key():
    """Mengambil secret key aktif dari Flask app atau environment dengan fallback lokal deterministik."""
    if has_app_context() and current_app.secret_key:
        key = current_app.secret_key
        return key.decode("utf-8") if isinstance(key, bytes) else str(key)
    return (
        os.environ.get("SECRET_KEY")
        or os.environ.get("FLASK_SECRET_KEY")
        or DEFAULT_DEV_SECRET_KEY
    )


def _get_fernet():
    """Menurunkan kunci Fernet 32-byte URL-safe base64 secara deterministik dari SECRET_KEY."""
    digest = hashlib.sha256(_get_secret_key().encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _encrypt_token(token_payload):
    """Mengenkripsi payload JSON token Google sebelum disimpan ke Flask session."""
    serialized = json.dumps(token_payload) if isinstance(token_payload, dict) else str(token_payload)
    return _get_fernet().encrypt(serialized.encode("utf-8")).decode("ascii")


def _decrypt_token(raw_token):
    """Mendekripsi token Google dari Flask session dengan fallback aman jika rusak/kunci berubah."""
    if not raw_token or not isinstance(raw_token, (str, bytes)):
        return None
    try:
        token_bytes = raw_token.encode("ascii") if isinstance(raw_token, str) else raw_token
        plaintext = _get_fernet().decrypt(token_bytes)
        data = json.loads(plaintext.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except (InvalidToken, ValueError, TypeError, UnicodeError, Exception):
        return None


def is_configured():
    """Cek apakah konfigurasi Google OAuth tersedia."""
    return bool(os.environ.get("GOOGLE_CREDENTIALS_JSON")) or os.path.exists(
        CREDENTIALS_FILE
    )


def _create_flow(redirect_uri, state=None, code_verifier=None):
    env_creds = os.environ.get("GOOGLE_CREDENTIALS_JSON")
    kwargs = {"scopes": SCOPES, "redirect_uri": redirect_uri}
    if state:
        kwargs["state"] = state
    if code_verifier:
        kwargs["code_verifier"] = code_verifier

    if env_creds:
        client_config = json.loads(env_creds)
        return Flow.from_client_config(client_config, **kwargs)
    return Flow.from_client_secrets_file(CREDENTIALS_FILE, **kwargs)


def get_credentials():
    """Membaca dan mendekripsi token Google milik user dari Flask session secara aman."""
    raw_token = session.get("gcal_token")
    if not raw_token:
        return None

    token_info = _decrypt_token(raw_token)
    if not token_info:
        session.pop("gcal_token", None)
        return None

    try:
        creds = Credentials.from_authorized_user_info(token_info, SCOPES)
    except Exception:
        session.pop("gcal_token", None)
        return None

    if creds and creds.expired:
        if creds.refresh_token:
            try:
                creds.refresh(Request())
                session["gcal_token"] = _encrypt_token(creds.to_json())
            except Exception:
                session.pop("gcal_token", None)
                return None
        else:
            session.pop("gcal_token", None)
            return None

    if creds and creds.valid:
        return creds

    session.pop("gcal_token", None)
    return None


def get_current_user():
    """Mengembalikan info user yang sedang login {'email': ..., 'name': ...}, guest, atau None."""
    if get_credentials():
        user = session.get("user")
        if user:
            return user
    if session.get("is_guest"):
        return dict(GUEST_USER)
    return None


def is_guest():
    return bool(session.get("is_guest")) and not is_connected()


def set_guest_session():
    """Mengaktifkan sesi Guest tanpa token Google OAuth."""
    session.pop("gcal_token", None)
    session.pop("user", None)
    session["is_guest"] = True


def is_connected():
    return not session.get("is_guest") and get_credentials() is not None


def logout():
    """Menghapus sesi login dan token Google user saat ini dengan mempertahankan bahasa & mata uang tampilan."""
    lang = session.get("lang")
    display_currency = session.get("display_currency")
    session.clear()
    if lang:
        session["lang"] = lang
    if display_currency:
        session["display_currency"] = display_currency


def get_auth_url(redirect_uri):
    flow = _create_flow(redirect_uri)
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    return auth_url, state, flow.code_verifier


def save_token_from_callback(authorization_response, redirect_uri, state, code_verifier):
    """Menyimpan token terenkripsi dan mengambil email + nama user dari Google."""
    flow = _create_flow(redirect_uri, state=state, code_verifier=code_verifier)
    flow.fetch_token(authorization_response=authorization_response)
    creds = flow.credentials
    session["gcal_token"] = _encrypt_token(creds.to_json())

    # Ambil info profil (email & nama) untuk memisahkan data per user
    oauth2_service = build("oauth2", "v2", credentials=creds)
    user_info = oauth2_service.userinfo().get().execute()
    session["user"] = {
        "email": user_info.get("email"),
        "name": user_info.get("name") or user_info.get("email"),
    }
    session.pop("is_guest", None)


_GCAL_CURRENCY_SYMBOLS = {
    "IDR": "Rp ",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CNY": "¥",
    "JPY": "¥",
}


def _format_event_price(price, currency="IDR"):
    code = (currency or "IDR").upper()
    sym = _GCAL_CURRENCY_SYMBOLS.get(code, f"{code} ")
    val = float(price or 0)
    if code == "IDR":
        return f"{sym}{int(round(val)):,}".replace(",", ".")
    if code == "JPY":
        return f"{sym}{int(round(val)):,}"
    return f"{sym}{val:,.2f}"


def _build_event_body(name, price, category, billing_cycle, next_billing_date, currency="IDR"):
    start_dt = datetime.strptime(next_billing_date, "%Y-%m-%d").date()
    end_dt = start_dt + timedelta(days=1)
    freq = "YEARLY" if "tahun" in (billing_cycle or "").lower() or "year" in (billing_cycle or "").lower() else "MONTHLY"
    price_label = _format_event_price(price, currency)

    return {
        "summary": f"Tagihan {name} ({price_label})",
        "description": (
            f"Pengingat otomatis dari SubTrack.\n"
            f"Kategori: {category}\n"
            f"Siklus: {billing_cycle}\n"
            f"Harga: {price_label}"
        ),
        "start": {"date": start_dt.isoformat()},
        "end": {"date": end_dt.isoformat()},
        "recurrence": [f"RRULE:FREQ={freq}"],
        "reminders": {
            "useDefault": False,
            "overrides": [
                {"method": "popup", "minutes": 3 * 24 * 60},
                {"method": "popup", "minutes": 1 * 24 * 60},
            ],
        },
    }


def create_calendar_event(name, price, category, billing_cycle, next_billing_date, currency="IDR"):
    if session.get("is_guest"):
        return None
    creds = get_credentials()
    if not creds:
        return None

    service = build("calendar", "v3", credentials=creds)
    event = _build_event_body(name, price, category, billing_cycle, next_billing_date, currency=currency)
    created = service.events().insert(calendarId="primary", body=event).execute()
    return created.get("id")


def update_calendar_event(
    event_id, name, price, category, billing_cycle, next_billing_date, currency="IDR"
):
    if session.get("is_guest"):
        return False
    creds = get_credentials()
    if not creds or not event_id:
        return False

    service = build("calendar", "v3", credentials=creds)
    event = _build_event_body(name, price, category, billing_cycle, next_billing_date, currency=currency)
    service.events().update(
        calendarId="primary", eventId=event_id, body=event
    ).execute()
    return True


def delete_calendar_event(event_id):
    if session.get("is_guest"):
        return False
    creds = get_credentials()
    if not creds or not event_id:
        return False

    service = build("calendar", "v3", credentials=creds)
    service.events().delete(calendarId="primary", eventId=event_id).execute()
    return True