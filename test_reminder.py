"""
Unit test untuk reminder.py (Anggota 3 / Inisial M).
Jalankan dengan: python -m unittest test_reminder.py -v
"""

import unittest
from datetime import date, timedelta

import reminder

HARI_INI = date(2026, 12, 1)


def tgl(selisih):
    return (HARI_INI + timedelta(days=selisih)).isoformat()


def sub(price, cycle="Bulanan", selisih=10, name="Tes"):
    return {"name": name, "price": price, "category": "Lainnya",
            "billing_cycle": cycle, "next_billing_date": tgl(selisih)}


class TestSisaHari(unittest.TestCase):
    def test_masa_depan(self):
        self.assertEqual(reminder.hitung_sisa_hari(tgl(5), HARI_INI), 5)

    def test_hari_ini(self):
        self.assertEqual(reminder.hitung_sisa_hari(tgl(0), HARI_INI), 0)

    def test_terlewat(self):
        self.assertEqual(reminder.hitung_sisa_hari(tgl(-4), HARI_INI), -4)

    def test_beda_tahun(self):
        self.assertEqual(reminder.hitung_sisa_hari("2027-01-01", HARI_INI), 31)

    def test_tanggal_tidak_valid(self):
        self.assertIsNone(reminder.hitung_sisa_hari("bukan-tanggal", HARI_INI))
        self.assertIsNone(reminder.hitung_sisa_hari("", HARI_INI))
        self.assertIsNone(reminder.hitung_sisa_hari(None, HARI_INI))


class TestStatus(unittest.TestCase):
    def test_batas_status(self):
        harapan = {
            -1: "terlewat", 0: "bahaya", 1: "bahaya",
            2: "peringatan", 3: "peringatan", 4: "aman", 30: "aman",
        }
        for sisa, status in harapan.items():
            self.assertEqual(reminder.tentukan_status(sisa), status, sisa)
        self.assertEqual(reminder.tentukan_status(None), "invalid")

    def test_teks_badge(self):
        self.assertEqual(reminder.teks_badge(3, "peringatan"), "H-3")
        self.assertEqual(reminder.teks_badge(0, "bahaya"), "Hari ini")
        self.assertEqual(reminder.teks_badge(-2, "terlewat"), "Terlewat")
        self.assertEqual(reminder.teks_badge(10, "aman"), "")


class TestPengeluaran(unittest.TestCase):
    def test_bulanan_dan_tahunan(self):
        data = [sub(50000), sub(1200000, "Tahunan")]
        self.assertEqual(reminder.calculate_monthly_total(data), 150000)
        self.assertEqual(reminder.calculate_yearly_total(data), 1800000)

    def test_daftar_kosong(self):
        self.assertEqual(reminder.calculate_monthly_total([]), 0)
        self.assertEqual(reminder.calculate_yearly_total([]), 0)

    def test_deteksi_siklus(self):
        self.assertTrue(reminder.is_tahunan("Tahunan"))
        self.assertTrue(reminder.is_tahunan("yearly"))
        self.assertFalse(reminder.is_tahunan("Bulanan"))
        self.assertFalse(reminder.is_tahunan(None))

    def test_mixed_currency_totals(self):
        usd_sub = {"name": "ChatGPT", "price": 10, "currency": "USD", "billing_cycle": "Bulanan", "next_billing_date": tgl(5)}
        idr_sub = {"name": "Spotify", "price": 181000, "currency": "IDR", "billing_cycle": "Bulanan", "next_billing_date": tgl(5)}
        self.assertEqual(reminder.calculate_monthly_total([usd_sub, idr_sub], "IDR"), 362000.0)
        self.assertEqual(reminder.calculate_monthly_total([usd_sub, idr_sub], "USD"), 20.0)
        self.assertEqual(reminder.calculate_yearly_total([usd_sub, idr_sub], "USD"), 240.0)

    def test_advance_billing_date(self):
        # Dec 4 entered on Dec 5 -> Jan 4 next year
        self.assertEqual(
            reminder.advance_billing_date("2026-12-04", "Bulanan", date(2026, 12, 5)),
            "2027-01-04",
        )
        # Due today Dec 5 -> Jan 5
        self.assertEqual(
            reminder.advance_billing_date("2026-12-05", "Bulanan", date(2026, 12, 5)),
            "2027-01-05",
        )
        # Multi-month overdue Oct 4 on Dec 5 -> jumps to Jan 4
        self.assertEqual(
            reminder.advance_billing_date("2026-10-04", "Bulanan", date(2026, 12, 5)),
            "2027-01-04",
        )
        # Month-end clamping: Jan 31 -> Feb 28
        self.assertEqual(
            reminder.advance_billing_date("2026-01-31", "Bulanan", date(2026, 2, 1)),
            "2026-02-28",
        )
        # Yearly leap day clamping: 2024-02-29 -> 2025-02-28
        self.assertEqual(
            reminder.advance_billing_date("2024-02-29", "Tahunan", date(2024, 3, 1)),
            "2025-02-28",
        )
        # Invalid date -> None
        self.assertIsNone(reminder.advance_billing_date("invalid", "Bulanan", date(2026, 12, 5)))


class TestProcess(unittest.TestCase):
    def test_urutan_dan_field(self):
        data = [sub(1, selisih=20, name="C"), sub(1, selisih=-1, name="A"),
                sub(1, selisih=2, name="B")]
        hasil = reminder.process_subscriptions(data, HARI_INI)
        self.assertEqual([s["name"] for s in hasil], ["A", "B", "C"])
        self.assertEqual(hasil[0]["badge_color"], "red")
        self.assertEqual(hasil[1]["badge_color"], "yellow")
        self.assertEqual(hasil[1]["badge_text"], "H-2")
        self.assertFalse(hasil[2]["is_due"])
        self.assertEqual(reminder.count_due(hasil), 2)

    def test_data_asli_tidak_berubah(self):
        data = [sub(1)]
        reminder.process_subscriptions(data, HARI_INI)
        self.assertNotIn("status", data[0])

    def test_tanggal_invalid_di_bawah(self):
        rusak = sub(1, name="Rusak")
        rusak["next_billing_date"] = "xx"
        hasil = reminder.process_subscriptions([rusak, sub(1, selisih=50)], HARI_INI)
        self.assertEqual(hasil[-1]["name"], "Rusak")
        self.assertEqual(hasil[-1]["due_text"], "Tanggal tidak valid")


if __name__ == "__main__":
    unittest.main()
