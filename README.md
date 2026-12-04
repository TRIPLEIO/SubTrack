# SubTrack — Subscription Reminder App

> Langganan rapi, dompet terkendali.

**Tugas Kelompok DDP1** — aplikasi web untuk mencatat langganan bulanan/tahunan
(Netflix, Spotify, Canva, dll.), mengingatkan tagihan yang akan jatuh tempo, dan
menghitung total pengeluaran langganan setiap bulan dan tahun.

---

## Daftar Isi

- [Fitur](#fitur)
- [Teknologi](#teknologi)
- [Struktur Folder](#struktur-folder)
- [Cara Menjalankan](#cara-menjalankan)
- [Cara Kerja Logika Pengingat](#cara-kerja-logika-pengingat)
- [Pengujian](#pengujian)
- [Pembagian Tugas Tim](#pembagian-tugas-tim)
- [Alur Kolaborasi Git](#alur-kolaborasi-git)

---

## Fitur

| Fitur | Keterangan |
|---|---|
| **CRUD langganan** | Tambah, lihat, edit, dan hapus data langganan (nama, harga, kategori, siklus, tanggal tagihan). |
| **Pengingat H-3** | Langganan yang jatuh tempo dalam ≤ 3 hari diberi badge otomatis: **kuning** untuk H-3/H-2, **merah** untuk H-1, hari ini, atau yang sudah terlewat. |
| **Ringkasan biaya** | Total pengeluaran per bulan dan estimasi per tahun. Langganan tahunan otomatis dihitung rata-rata bulanannya (harga ÷ 12). |
| **Pencarian real-time** | Cari langganan berdasarkan nama atau kategori langsung saat mengetik. |
| **Filter** | Filter berdasarkan siklus (Semua / Bulanan / Tahunan), kategori, dan tombol "Jatuh Tempo ≤ 3 Hari". |
| **Urutkan** | Jatuh tempo terdekat (default), biaya termahal, biaya termurah, atau nama A–Z. |
| **API JSON** | `GET /api/subscriptions` mengembalikan data langganan beserta status pengingatnya. |

## Teknologi

- **Python 3** + **Flask**: server web dan routing
- **SQLite**: database lokal (file `subscriptions.db`, dibuat otomatis)
- **HTML (Jinja2), CSS, JavaScript**: tampilan dan interaksi di browser
- **Git & GitHub**: kolaborasi dengan *feature branch* dan *pull request*

## Struktur Folder

```
tugas-kelompok-ddp1-exp/
├── app.py                   # Routing Flask (auth/guest, CRUD, history/trash, backup/restore, API)
├── database.py              # Koneksi SQLite, CRUD langganan, history/trash, dan notifikasi
├── gcal_service.py          # Google OAuth 2.0, enkripsi Fernet token sesi, dan Google Calendar sync
├── reminder.py              # Logika sisa hari, status H-3, total biaya bulanan/tahunan
├── test_reminder.py         # Unit test untuk reminder.py
├── test_history_trash.py    # Integration test untuk History & Trashbin (30-day retention)
├── test_offline_features.py # Integration test untuk batch actions, backup/restore, export & UI
├── test_auth_sync_notif.py  # Integration test untuk Guest/Google Auth, sync, Fernet & notifikasi
├── requirements.txt         # Daftar library Python (Flask, gunicorn, cryptography, Google API)
├── .env.example             # Contoh konfigurasi environment variables
├── templates/
│   ├── base.html            # Kerangka HTML utama & favicon
│   ├── index.html           # Dashboard: 3-card bento KPI + filter + daftar langganan
│   ├── form.html            # Form tambah / edit langganan
│   ├── login.html           # Halaman masuk (Google OAuth & Guest Mode)
│   ├── history.html         # Arsip riwayat langganan terdahulu
│   ├── trash.html           # Sampah (retensi 30 hari) & pemulihan
│   ├── _panels.html         # Side drawers (Auth, Notifikasi, Preferensi, Kalender Bulanan)
│   └── _icons.html          # Kumpulan ikon SVG & brand mark geometris
└── static/
    ├── style.css            # Gaya dasar, layout, form, dan komponen
    ├── theme.css            # Token Light/Dark mode, aksen warna, bento KPI, drawer, dan responsif
    ├── favicon.svg          # Favicon SVG geometris 32x32
    ├── app.js               # Kalkulasi total, format harga, search/filter/sort, bulk notifikasi
    ├── fx.js                # Custom select/datepicker, modal konfirmasi, toast, validasi form
    ├── widgets.js           # Drawer, tema/bahasa, kalender bulanan, multi-select, backup restore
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

5. Buka **http://127.0.0.1:5000** di browser.
   Database `subscriptions.db` otomatis dibuat saat aplikasi pertama kali dijalankan.

## Cara Kerja Logika Pengingat

Semua perhitungan dilakukan di Python (`reminder.py`) dengan modul bawaan `datetime`,
lalu hasilnya dikirim ke HTML oleh `app.py`.

```
database.py ──► app.py ──► reminder.process_subscriptions() ──► index.html ──► app.js / widgets.js / fx.js / notifications.js
 (data mentah)              (tambah sisa hari, status, badge)    (tampilkan)    (search/filter/sort, drawer, notifikasi)
```

**1. Sisa hari**: `hitung_sisa_hari()`

```python
sisa_hari = (tanggal_tagihan - date.today()).days
```

**2. Status & badge**: `tentukan_status()`

| Sisa hari | Status | Badge |
|---|---|---|
| < 0 | `terlewat` | 🔴 Terlewat |
| 0 – 1 | `bahaya` | 🔴 Hari ini / H-1 |
| 2 – 3 | `peringatan` | 🟡 H-2 / H-3 |
| > 3 | `aman` | (tanpa badge) |
| tanggal tidak valid | `invalid` | (ditaruh paling bawah) |

**3. Total biaya**: `calculate_monthly_total()` & `calculate_yearly_total()`

- Langganan bulanan: biaya per bulan = harga
- Langganan tahunan: biaya per bulan = harga ÷ 12
- Total tahunan = total biaya per bulan × 12

Contoh: Netflix Rp54.000/bulan + Canva Rp1.200.000/tahun
→ per bulan = 54.000 + 100.000 = **Rp154.000**, per tahun = **Rp1.848.000**.

## Pengujian

```bash
# Unit test logika reminder (13 test: sisa hari, status H-3, total biaya, edge case)
python -m unittest test_reminder.py -v

# Simulasi dengan data dummy di terminal
python reminder.py
```

Edge case yang diuji: tagihan jatuh tempo hari ini (H-0), tagihan yang sudah lewat,
pergantian tahun, daftar langganan kosong, tanggal tidak valid, dan pencarian yang
tidak menemukan hasil (muncul pesan "Tidak ada langganan yang cocok").

## Pembagian Tugas Tim

| Anggota | Peran | Branch | File Utama |
|---|---|---|---|
| **P** | Backend & Database | `feat/backend-db` | `app.py`, `database.py`, `gcal_service.py`, `requirements.txt`, `.gitignore` |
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

---

## Design / Credits

Visual direction and modular bento layout rhythm inspired by RonDesignLab.
