"""
auth.py — Modul autentikasi Guest Mode vs. Signed-In Mode (Google OAuth 2.0).

Menggunakan scope minimal Google Calendar:
    https://www.googleapis.com/auth/calendar.events
"""

import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"


def load_env_file(env_path=None):
    """Memuat variabel dari file .env lokal jika ada (tanpa library eksternal)."""
    path = env_path or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for raw_line in fh:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key:
                    os.environ.setdefault(key, val)
    except OSError:
        pass


load_env_file()


def get_oauth_config(fallback_redirect_uri=None):
    """Membaca konfigurasi OAuth 2.0 dari environment variables."""
    return {
        "client_id": os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
        "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET", "").strip(),
        "redirect_uri": os.environ.get("GOOGLE_REDIRECT_URI", "").strip()
        or fallback_redirect_uri
        or "",
    }


def is_oauth_configured():
    """True jika GOOGLE_CLIENT_ID dan GOOGLE_CLIENT_SECRET tersedia."""
    cfg = get_oauth_config()
    return bool(cfg["client_id"] and cfg["client_secret"])


def is_signed_in(session):
    """True jika pengguna sedang berada di Signed-In Mode dengan token Google."""
    return (
        session.get("auth_mode") == "google"
        and bool(session.get("google_access_token"))
    )


def get_auth_state(session):
    """Mengembalikan ringkasan status autentikasi untuk UI & API."""
    signed_in = is_signed_in(session)
    return {
        "mode": "google" if signed_in else "guest",
        "signed_in": signed_in,
        "oauth_configured": is_oauth_configured(),
        "label": session.get("google_label") or ("Google Account" if signed_in else "Guest (Local-Only)"),
    }


def set_guest_mode(session):
    """Mengaktifkan Guest Mode (offline/lokal) dan menghapus kredensial sesi Google."""
    session["auth_mode"] = "guest"
    session.pop("google_access_token", None)
    session.pop("google_refresh_token", None)
    session.pop("google_token_expiry", None)
    session.pop("google_label", None)
    session.pop("oauth_state", None)


def set_signed_in_session(session, token_data, label="Google Account"):
    """Menyimpan token OAuth 2.0 ke sesi Flask untuk Signed-In Mode."""
    expires_in = int(token_data.get("expires_in", 3600))
    session["auth_mode"] = "google"
    session["google_access_token"] = token_data["access_token"]
    if token_data.get("refresh_token"):
        session["google_refresh_token"] = token_data["refresh_token"]
    session["google_token_expiry"] = int(time.time()) + max(0, expires_in - 30)
    session["google_label"] = label


def build_authorization_url(session, redirect_uri):
    """Membuat URL OAuth 2.0 Google dengan scope minimal calendar.events."""
    cfg = get_oauth_config(fallback_redirect_uri=redirect_uri)
    if not cfg["client_id"] or not cfg["client_secret"]:
        raise RuntimeError("Google OAuth belum dikonfigurasi (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET).")

    state = secrets.token_urlsafe(24)
    session["oauth_state"] = state
    params = {
        "client_id": cfg["client_id"],
        "redirect_uri": cfg["redirect_uri"],
        "response_type": "code",
        "scope": GOOGLE_CALENDAR_SCOPE,
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"


def _post_token(form_data):
    """Mengirim request token ke Google OAuth endpoint."""
    body = urllib.parse.urlencode(form_data).encode("utf-8")
    req = urllib.request.Request(
        GOOGLE_TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def exchange_code_for_tokens(code, redirect_uri):
    """Menukar authorization code dengan access_token & refresh_token."""
    cfg = get_oauth_config(fallback_redirect_uri=redirect_uri)
    return _post_token(
        {
            "code": code,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "redirect_uri": cfg["redirect_uri"],
            "grant_type": "authorization_code",
        }
    )


def get_valid_access_token(session):
    """Mengembalikan access_token yang masih berlaku (otomatis refresh jika kedaluwarsa)."""
    if not is_signed_in(session):
        return None
    expiry = int(session.get("google_token_expiry") or 0)
    if time.time() < expiry:
        return session.get("google_access_token")

    refresh_token = session.get("google_refresh_token")
    if not refresh_token or not is_oauth_configured():
        return session.get("google_access_token")

    cfg = get_oauth_config()
    try:
        refreshed = _post_token(
            {
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            }
        )
        set_signed_in_session(session, refreshed, label=session.get("google_label", "Google Account"))
        return session.get("google_access_token")
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, ValueError):
        return None
