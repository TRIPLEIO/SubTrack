import csv
import io
import json
import os
from datetime import date, datetime
from functools import wraps
from flask import (
    Flask,
    Response,
    render_template,
    request,
    redirect,
    url_for,
    jsonify,
    session,
)
from werkzeug.middleware.proxy_fix import ProxyFix
import database as db
import gcal_service as gcal

try:
    import reminder
except ImportError:
    reminder = None

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "subtrack-dev-secret-key")
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

db.init_db()

CURRENCY_SYMBOLS = {
    "IDR": "Rp ",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "CNY": "¥",
    "JPY": "¥",
}


@app.context_processor
def inject_auth_state():
    """Menyediakan variabel auth_state untuk seluruh template V3."""
    user = gcal.get_current_user()
    return {
        "auth_state": {
            "signed_in": bool(user),
            "oauth_configured": gcal.is_configured(),
            "user": user,
        }
    }


@app.template_filter("format_currency")
def format_currency(amount, currency="IDR"):
    code = (currency or "IDR").upper()
    sym = CURRENCY_SYMBOLS.get(code, f"{code} ")
    try:
        val = float(amount)
    except (TypeError, ValueError):
        return f"{sym}0"
    if code in ("IDR", "JPY"):
        return f"{sym}{int(round(val)):,}".replace(",", ".")
    return f"{sym}{val:,.2f}"


def login_required(f):
    """Melindungi halaman agar hanya bisa diakses oleh user yang sudah login."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not gcal.get_current_user():
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


@app.route("/login")
def login():
    if gcal.get_current_user():
        return redirect(url_for("index"))
    return render_template("login.html")


@app.route("/logout")
@app.route("/auth/logout", methods=["POST", "GET"])
def logout():
    gcal.logout()
    return redirect(url_for("login"))


@app.route("/auth/google/login")
def auth_google_login():
    return redirect(url_for("connect_calendar"))


@app.route("/auth/logout-post", methods=["POST"])
def auth_logout():
    gcal.logout()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    current_user = gcal.get_current_user()
    email = current_user["email"]
    subscriptions = db.get_all_subscriptions(email)
    history_count = len(db.get_history_subscriptions(email))
    trash_count = len(db.get_trash_subscriptions(email))

    if reminder:
        subscriptions = reminder.process_subscriptions(subscriptions)
        total_monthly = reminder.calculate_monthly_total(subscriptions)
        total_yearly = reminder.calculate_yearly_total(subscriptions)
        due_count = reminder.count_due(subscriptions)
    else:
        total_monthly = sum(sub["price"] for sub in subscriptions)
        total_yearly = total_monthly * 12
        due_count = 0

    categories = sorted({sub["category"] for sub in subscriptions})

    return render_template(
        "index.html",
        subscriptions=subscriptions,
        total_monthly=total_monthly,
        total_yearly=total_yearly,
        due_count=due_count,
        categories=categories,
        current_user=current_user,
        history_count=history_count,
        trash_count=trash_count,
    )


@app.route("/connect-calendar")
def connect_calendar():
    if not gcal.is_configured():
        return redirect(url_for("login"))
    redirect_uri = url_for("oauth2callback", _external=True)
    auth_url, state, code_verifier = gcal.get_auth_url(redirect_uri)
    session["oauth_state"] = state
    session["code_verifier"] = code_verifier
    return redirect(auth_url)


@app.route("/oauth2callback")
def oauth2callback():
    redirect_uri = url_for("oauth2callback", _external=True)
    gcal.save_token_from_callback(
        request.url,
        redirect_uri,
        session.get("oauth_state"),
        session.get("code_verifier"),
    )
    return redirect(url_for("index"))


@app.route("/add", methods=["GET", "POST"])
@login_required
def add():
    user_email = gcal.get_current_user()["email"]

    if request.method == "POST":
        name = request.form["name"]
        price = float(request.form["price"])
        currency = request.form.get("currency", "IDR")
        category = request.form["category"]
        billing_cycle = request.form["billing_cycle"]
        next_billing_date = request.form["next_billing_date"]

        gcal_event_id = None
        sync_status = "Local Only"
        if gcal.is_connected():
            try:
                gcal_event_id = gcal.create_calendar_event(
                    name, price, category, billing_cycle, next_billing_date
                )
                sync_status = "Synced" if gcal_event_id else "Sync Failed"
            except Exception as e:
                print("Gagal sync tambah ke Google Calendar:", e)
                sync_status = "Sync Failed"

        db.add_subscription(
            user_email,
            name,
            price,
            category,
            billing_cycle,
            next_billing_date,
            gcal_event_id,
            currency=currency,
            sync_status=sync_status,
        )
        return redirect(url_for("index"))

    return render_template("form.html", subscription=None)


@app.route("/edit/<int:sub_id>", methods=["GET", "POST"])
@login_required
def edit(sub_id):
    user_email = gcal.get_current_user()["email"]
    subscription = db.get_subscription_by_id(sub_id, user_email)
    if not subscription:
        return "Langganan tidak ditemukan", 404

    if request.method == "POST":
        name = request.form["name"]
        price = float(request.form["price"])
        currency = request.form.get("currency", subscription.get("currency", "IDR"))
        category = request.form["category"]
        billing_cycle = request.form["billing_cycle"]
        next_billing_date = request.form["next_billing_date"]
        sync_status = subscription.get("sync_status", "Local Only")

        if gcal.is_connected() and subscription.get("gcal_event_id"):
            try:
                gcal.update_calendar_event(
                    subscription["gcal_event_id"],
                    name,
                    price,
                    category,
                    billing_cycle,
                    next_billing_date,
                )
                sync_status = "Synced"
            except Exception as e:
                print("Gagal sync edit ke Google Calendar:", e)
                sync_status = "Sync Failed"

        db.update_subscription(
            sub_id,
            user_email,
            name,
            price,
            category,
            billing_cycle,
            next_billing_date,
            subscription.get("gcal_event_id"),
            currency=currency,
            sync_status=sync_status,
        )
        return redirect(url_for("index"))

    return render_template("form.html", subscription=subscription)


@app.route("/archive/<int:sub_id>", methods=["POST"])
@login_required
def archive(sub_id):
    user_email = gcal.get_current_user()["email"]
    db.archive_subscription(sub_id, user_email)
    return redirect(url_for("index"))


@app.route("/batch/archive", methods=["POST"])
@login_required
def batch_archive():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            db.archive_subscription(int(raw_id), user_email)
    return redirect(url_for("index"))


@app.route("/batch/delete", methods=["POST"])
@login_required
def batch_delete():
    user_email = gcal.get_current_user()["email"]
    for raw_id in request.form.getlist("ids"):
        if raw_id.isdigit():
            db.move_to_trash(int(raw_id), user_email)
    return redirect(url_for("index"))


@app.route("/delete/<int:sub_id>", methods=["POST"])
@login_required
def delete(sub_id):
    user_email = gcal.get_current_user()["email"]
    subscription = db.get_subscription_by_id(sub_id, user_email)

    if subscription and gcal.is_connected() and subscription.get("gcal_event_id"):
        try:
            gcal.delete_calendar_event(subscription["gcal_event_id"])
        except Exception as e:
            print("Gagal sync hapus ke Google Calendar:", e)

    db.move_to_trash(sub_id, user_email)
    if request.form.get("next") == "history":
        return redirect(url_for("history"))
    return redirect(url_for("index"))


@app.route("/history")
@login_required
def history():
    user_email = gcal.get_current_user()["email"]
    subs = db.get_history_subscriptions(user_email)
    for sub in subs:
        sub["ended_label"] = sub.get("ended_at") or "-"
    trash_count = len(db.get_trash_subscriptions(user_email))
    return render_template("history.html", subscriptions=subs, trash_count=trash_count)


@app.route("/history/restore/<int:sub_id>", methods=["POST"])
@login_required
def history_restore(sub_id):
    user_email = gcal.get_current_user()["email"]
    db.restore_from_history(sub_id, user_email)
    return redirect(url_for("history"))


@app.route("/trash")
@login_required
def trash():
    user_email = gcal.get_current_user()["email"]
    subs = db.get_trash_subscriptions(user_email)
    today = date.today()
    for sub in subs:
        del_str = sub.get("deleted_at") or today.isoformat()
        sub["deleted_label"] = del_str
        try:
            del_date = datetime.strptime(del_str, "%Y-%m-%d").date()
            elapsed = (today - del_date).days
        except ValueError:
            elapsed = 0
        days_left = max(0, db.TRASH_RETENTION_DAYS - elapsed)
        sub["days_until_purge"] = days_left
        sub["purge_countdown"] = f"{days_left} hari lagi"
    return render_template(
        "trash.html",
        subscriptions=subs,
        retention_days=db.TRASH_RETENTION_DAYS,
    )


@app.route("/trash/restore/<int:sub_id>", methods=["POST"])
@login_required
def trash_restore(sub_id):
    user_email = gcal.get_current_user()["email"]
    db.restore_from_trash(sub_id, user_email)
    return redirect(url_for("trash"))


@app.route("/trash/delete/<int:sub_id>", methods=["POST"])
@login_required
def trash_delete(sub_id):
    user_email = gcal.get_current_user()["email"]
    db.delete_subscription(sub_id, user_email)
    return redirect(url_for("trash"))


@app.route("/trash/empty", methods=["POST"])
@login_required
def trash_empty():
    user_email = gcal.get_current_user()["email"]
    db.empty_trash(user_email)
    return redirect(url_for("trash"))


@app.route("/api/subscriptions", methods=["GET"])
@login_required
def api_get_subscriptions():
    user_email = gcal.get_current_user()["email"]
    subscriptions = db.get_all_subscriptions(user_email)
    if reminder:
        subscriptions = reminder.process_subscriptions(subscriptions)
    return jsonify(subscriptions)


@app.route("/api/backup", methods=["GET"])
@login_required
def api_backup():
    user_email = gcal.get_current_user()["email"]
    records = db.get_all_user_records(user_email)
    payload = json.dumps({"subscriptions": records}, indent=2)
    return Response(
        payload,
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=subtrack-backup.json"},
    )


@app.route("/api/export-report", methods=["GET"])
@login_required
def api_export_report():
    user_email = gcal.get_current_user()["email"]
    fmt = request.args.get("format", "json").lower()
    records = db.get_all_subscriptions(user_email)
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Name", "Price", "Currency", "Category", "Cycle", "Next Billing Date"])
        for r in records:
            writer.writerow([
                r["name"], r["price"], r.get("currency", "IDR"),
                r["category"], r["billing_cycle"], r["next_billing_date"],
            ])
        return Response(
            buf.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=subtrack-report.csv"},
        )
    return Response(
        json.dumps({"subscriptions": records}, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=subtrack-report.json"},
    )


if __name__ == "__main__":
    app.run(debug=True)