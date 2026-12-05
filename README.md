# SubTrack — Subscription Reminder App

> Langganan rapi, dompet terkendali.

**Tugas Kelompok DDP1** — aplikasi web untuk mencatat langganan bulanan/tahunan (Netflix, Spotify, Canva, dll.), memantau jadwal tagihan lewat *timeline* 30 hari, mengingatkan tagihan yang akan jatuh tempo, serta menghitung total pengeluaran bulanan dan tahunan dalam mata uang pilihan.

---

## Daftar Isi

- [Fitur](#fitur)
- [Teknologi](#teknologi)
- [Struktur Folder](#struktur-folder)
- [Cara Menjalankan](#cara-menjalankan)
- [Cara Kerja Logika Pengingat](#cara-kerja-logika-pengingat)
- [Arsitektur Keamanan](#arsitektur-keamanan)
- [Pengujian](#pengujian)
- [Pembagian Tugas Tim](#pembagian-tugas-tim)
- [Alur Kolaborasi Git](#alur-kolaborasi-git)
- [Google OAuth 2.0 Setup](#google-oauth-20-setup-optional--for-google-calendar-sync)

---

## Fitur

| Fitur | Keterangan |
|---|---|
| **CRUD & tandai lunas** | Tambah, lihat, edit (hanya langganan aktif), **Tandai lunas** 1-klik (`POST /mark-paid/<id>`) untuk tagihan hari ini/terlewat agar maju ke siklus berikutnya, serta bantuan otomatis di form bila tanggal yang dipilih sudah lewat. |
| **Ringkasan pengeluaran & mata uang tampilan** | Total pengeluaran bulanan & estimasi tahunan (`harga ÷ 12` untuk tahunan). Pemilih **Display currency** (`IDR`, `USD`, `EUR`, `GBP`, `CNY`, `JPY`) di Settings berbagi satu sumber kurs (`reminder.py` → backend & frontend); form tambah otomatis mengikuti mata uang tampilan, sementara nominal asli tetap utuh di SQLite. |
| **Timeline tagihan 30 hari** | Sumbu tanggal horizontal bulanan dengan titik proporsional biaya, batas 3 jalur vertikal + pil cluster `+N` untuk tanggal padat, navigasi antarbulan, tombol lompat ke bulan tagihan berikutnya, *unselect* (klik ulang / klik luar / `Esc`), serta tidak memproyeksikan tagihan bulan sebelumnya yang belum dibayar sebagai tagihan mendatang. |
| **Pengingat & notifikasi** | Milestone otomatis **Terlewat, Hari Ini, H-1, H-2, H-3, dan H-7**; panel notifikasi berkelompok mengikuti bahasa & Display currency aktif, *mark read*, *bulk dismiss*, dan notifikasi desktop terdeduplikasi. |
| **Pencarian, filter & sortir** | Cari real-time berdasarkan nama/kategori, filter siklus (`Semua` / `Bulanan` / `Tahunan`), filter `Jatuh Tempo ≤ 3 Hari`, kategori, dan urutan (jatuh tempo terdekat, termahal, termurah, nama A–Z). |
| **Riwayat, Sampah & aksi massal** | Arsipkan langganan aktif ke **History**, pindahkan ke **Trash** dengan retensi otomatis **30 hari**, pulihkan satuan/massal (otomatis membuat ulang event Google Calendar bila masuk), atau hapus permanen. |
| **Backup, Restore & Ekspor** | Backup/restore seluruh data lokal sebagai JSON (`GET /api/backup`, `POST /api/restore` dengan validasi siklus & tanggal) dan ekspor laporan ringkasan CSV/JSON (`GET /api/export-report`). |
| **Dwibahasa & Tema** | Toggle **Bahasa Indonesia / English** (`POST /api/language`) menyeluruh (termasuk seluruh drawer & toast), **Light / Dark Mode**, dan 3 aksen warna (*Ink*, *Terracotta*, *Slate*). |
| **Guest Mode & Google Calendar Sync** | **Guest Mode** berjalan 100% offline/lokal. Opsional: masuk dengan **Google OAuth 2.0** untuk sinkronisasi jadwal tagihan ke Google Calendar (`calendar.events`) saat tambah, edit, tandai lunas, maupun pulihkan dari Riwayat/Sampah. |
| **API & Aksi** | `GET /api/subscriptions`, `GET /api/notifications`, `POST /mark-paid/<id>`, `POST /api/display-currency`, `POST /api/language`, `POST /api/calendar/sync`, `GET /api/backup`, `POST /api/restore`, `GET /api/export-report`. |

## Teknologi

- **Python 3** + **Flask**: server web, routing, dan template rendering
- **SQLite**: database lokal (file `subscriptions.db`, dibuat dan dimigrasi otomatis)
- **Cryptography (Fernet)**: enkripsi token Google OAuth di sesi Flask
- **Google API Client & OAuthlib**: autentikasi Google OAuth 2.0 (PKCE) & sinkronisasi Google Calendar
- **HTML (Jinja2), CSS, JavaScript**: antarmuka datar minimalis (*zero-gradient*), responsif mobile & desktop, tanpa framework frontend eksternal
- **Git & GitHub**: kolaborasi dengan *feature branch* dan *pull request*

## Struktur Folder

```
tugas-kelompok-ddp1-exp/
├── app.py                   # Routing Flask (auth/guest, CRUD, mark-paid, history/trash, display currency, backup/restore, API, security headers)
├── database.py              # Koneksi SQLite terparameterisasi, CRUD langganan, history/trash (30 hari), dan notifikasi (termasuk overdue & H-2)
├── gcal_service.py          # Google OAuth 2.0 (PKCE), enkripsi Fernet token sesi, dan Google Calendar sync
├── reminder.py              # Sumber kurs tunggal, sisa hari, status H-3, advance_billing_date(), dan total biaya multi-mata uang
├── test_reminder.py         # Unit test untuk reminder.py (15 test: sisa hari, status, multi-currency, advance_billing_date)
├── test_history_trash.py    # Integration test untuk History & Trash (5 test: retensi 30 hari, batch restore/purge)
├── test_offline_features.py # Integration test untuk display currency, mark-paid, batch, backup/restore, export, IDOR & security headers (16 test)
├── test_auth_sync_notif.py  # Integration test untuk Guest/Google Auth, OAuth state, Fernet token, sync edit/restore & notifikasi (13 test)
├── requirements.txt         # Daftar library Python (Flask, gunicorn, cryptography, Google API)
├── .env.example             # Contoh konfigurasi environment variables (SECRET_KEY, FLASK_DEBUG, Google OAuth)
├── templates/
│   ├── base.html            # Kerangka HTML utama, theme bootstrap, data-currency, data-rates, dan favicon
│   ├── index.html           # Dashboard: hero total, timeline 30 hari, filter, baris langganan & tombol Tandai lunas
│   ├── form.html            # Form tambah / edit langganan (default mata uang aktif + bantuan tanggal lewat)
│   ├── login.html           # Halaman masuk (Google OAuth & Guest Mode)
│   ├── history.html         # Arsip riwayat langganan terdahulu
│   ├── trash.html           # Sampah (retensi 30 hari) & pemulihan
│   ├── _panels.html         # Side drawers (Account & Sync, Notifikasi, Settings: Language/Currency/Theme/Backup/Privacy)
│   └── _icons.html          # Kumpulan ikon SVG & brand mark geometris
└── static/
    ├── style.css            # Gaya struktural dasar, layout, form, dan komponen
    ├── theme.css            # Token Light/Dark mode, aksen warna, hero summary, timeline 30 hari, drawer, dan responsif
    ├── favicon.svg          # Favicon SVG geometris 32x32
    ├── app.js               # Konversi & format mata uang tampilan, timeline 30 hari, search/filter/sort, bulk notifikasi
    ├── fx.js                # Custom select/datepicker, modal konfirmasi, toast, validasi form, animasi total
    ├── widgets.js           # Drawer, overflow menu, toggle bahasa/mata uang/tema/aksen, multi-select, backup restore
    └── notifications.js     # Polling & render notifikasi tagihan dari /api/notifications
```

## Cara Menjalankan

1. **Clone repositori**
   ```bash
   git clone https://github.com/TRIPLEIO/tugas-kelompok-ddp1.git
   cd tugas-kelompok-ddp1
   ```

2. **(Opsional) Buat virtual environment**
   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # macOS / Linux
   source venv/bin/activate
   ```

3. **Install dependensi**
   ```bash
   pip install -r requirements.txt
   ```

4. **Jalankan aplikasi**
   ```bash
   python app.py
   ```
   Untuk mode debug saat pengembangan lokal, aktifkan secara eksplisit melalui environment variable `FLASK_DEBUG=1` (default `False`).

5. Buka **http://127.0.0.1:5000** di browser.
   Database `subscriptions.db` otomatis dibuat saat aplikasi pertama kali dijalankan.

## Cara Kerja Logika Pengingat

Perhitungan tanggal dan status dilakukan di Python (`reminder.py`) menggunakan modul bawaan `datetime`, lalu dikirim ke template dan komponen frontend.

```
database.py ──► app.py ──► reminder.process_subscriptions() ──► index.html ──► app.js / widgets.js / fx.js / notifications.js
 (data mentah)              (sisa hari, status, total)           (tampilkan)    (timeline 30 hari, currency, filter, notifikasi)
```

**1. Sisa hari**: `hitung_sisa_hari()`

```python
sisa_hari = (tanggal_tagihan - date.today()).days
```

**2. Status & prioritas**: `tentukan_status()`

| Sisa hari | Status | Keterangan |
|---|---|---|
| `< 0` | `terlewat` | Terlewat (ditandai sinyal mendesak) |
| `0 – 1` | `bahaya` | Hari ini / H-1 |
| `2 – 3` | `peringatan` | H-2 / H-3 |
| `> 3` | `aman` | Normal |
| tanggal tidak valid | `invalid` | Ditaruh paling bawah |

**3. Total biaya, konversi & pemajuan siklus**:
- Langganan bulanan: biaya per bulan = `harga`
- Langganan tahunan: biaya per bulan = `harga ÷ 12`
- Total tahunan = `total biaya per bulan × 12`
- Konversi tampilan ke **Display currency** (`IDR`, `USD`, `EUR`, `GBP`, `CNY`, `JPY`) bersumber dari satu tabel kurs (`reminder.CURRENCY_RATES_IDR`) dan dihitung saat render tanpa mengubah nominal asli di SQLite.
- `advance_billing_date()` memajukan tanggal tagihan terlewat / hari ini ke siklus bulanan atau tahunan berikutnya dengan *month-end clamping* aman (`31 Jan → 28 Feb`, kabisat `29 Feb → 28 Feb`).

## Arsitektur Keamanan

- **OAuth 2.0 PKCE & State Validation:** Callback `/oauth2callback` memverifikasi `state` secara *constant-time* (`hmac.compare_digest`), menggunakan PKCE `code_verifier`, serta meminta scope minimal (`calendar.events`, `openid`, `userinfo`).
- **Sesi & Enkripsi Token:** Cookie sesi memakai `HttpOnly`, `SameSite=Lax`, dan `Secure` otomatis pada deployment HTTPS (`ProxyFix`). Token Google OAuth dienkripsi dengan **Fernet** sebelum disimpan ke sesi dan dibersihkan aman bila rusak/kunci berubah.
- **Isolasi Data (Anti-IDOR):** Seluruh rute dan endpoint dilindungi `@login_required`; semua operasi baca/ubah/arsip/pulih/hapus/batch/notifikasi di `database.py` mengikat `user_email = ?` dari sesi aktif.
- **SQLite Terparameterisasi & Validasi Input:** Seluruh query SQLite menggunakan parameter `?`, harga non-finite (`NaN`/`Inf`) dan negatif ditolak, unggahan restore dibatasi 2 MB, dan redirect Referer dijaga oleh `_safe_local_redirect`.
- **HTTP Security Headers & Safe Defaults:** `@app.after_request` menambahkan `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, dan `Referrer-Policy: strict-origin-when-cross-origin`. `app.run` tidak meng-hardcode `debug=True`.

## Pengujian

Jalankan seluruh test suite (49 unit & integration tests) dan verifikasi kompilasi modul:

```bash
# Seluruh unit & integration tests (49 test)
python -m unittest discover -v

# Verifikasi syntax seluruh modul Python
python -m py_compile app.py database.py gcal_service.py reminder.py

# Simulasi logika pengingat dengan data dummy di terminal
python reminder.py
```

Cakupan pengujian meliputi: logika pengingat H-3, multi-mata uang & `advance_billing_date()` (`test_reminder.py`), History & Trash retensi 30 hari (`test_history_trash.py`), display currency, mark-paid, guard edit/arsip item non-aktif, batch actions, backup/restore JSON, ekspor CSV/JSON, proteksi open-redirect, isolasi IDOR lintas user, dan security headers (`test_offline_features.py`), serta Guest/Google OAuth, enkripsi Fernet, sinkronisasi Calendar pada edit/restore, dan notifikasi overdue/H-2 (`test_auth_sync_notif.py`).

## Pembagian Tugas Tim

| Anggota | Peran | Branch | File Utama |
|---|---|---|---|
| **P** | Backend & Database | `feat/backend-db` | `app.py`, `database.py`, `gcal_service.py`, `requirements.txt`, `.env.example` |
| **A** | Frontend UI (HTML/CSS) | `feat/frontend-ui` | `templates/*.html`, `static/style.css`, `static/theme.css`, `static/favicon.svg`, `static/app.js` |
| **M** | Logic Reminder, JavaScript & Dokumentasi | `feat/reminder-logic` | `reminder.py`, `static/widgets.js`, `static/notifications.js`, `static/fx.js`, `README.md` |

## Alur Kolaborasi Git

1. Setiap anggota bekerja di *feature branch* masing-masing, tidak langsung di `main`.
2. Commit kecil dan rutin dengan pesan deskriptif (`feat: ...`, `fix: ...`, `docs: ...`).
3. Setelah fitur jalan di lokal, buka **Pull Request** ke `main`.
4. Anggota lain melakukan **code review** dan **approve** sebelum di-merge.
5. Perbaikan setelah merge dilakukan lewat branch kecil `fix/...` atau `docs/...`.

---

## Google OAuth 2.0 Setup (Optional — for Google Calendar Sync)

Guest Mode works **100% offline/locally** without any Google credentials. To unlock **Signed-In Mode** and **Google Calendar Sync** (`https://www.googleapis.com/auth/calendar.events`):

1. Open **Google Cloud Console** and enable the **Google Calendar API**.
2. Go to **APIs & Services → Credentials → Create Credentials → OAuth client ID** and choose **Web application**.
3. Under **Authorized redirect URIs**, add:
   `http://127.0.0.1:5000/oauth2callback`
4. Under **OAuth consent screen → Test users**, add your Google email while the app is in **Testing** mode.
5. Provide your OAuth client credentials using either:
   - **Local file:** download the OAuth client JSON and save it as `credentials.json` in the project root (do not commit to Git), **or**
   - **Environment variable (cloud/production):** set `GOOGLE_CREDENTIALS_JSON` with the full OAuth client JSON string and set a strong `SECRET_KEY` (see `.env.example`).
