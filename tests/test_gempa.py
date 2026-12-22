import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from gempa import bmkg, katalog, proses, usgs
from gempa.analisis import gardner_knopoff, zaliapin
from gempa.util import iso, jarak_km

FIX = Path(__file__).parent / "fixtures"
AKAR = Path(__file__).resolve().parents[1]
TAHUN = 365.25 * 86400


def katalog_sintetis(seed=1):
    """Gempa latar acak (Poisson, G-R b=1) + satu gempa M7.5 dengan susulan berpola Omori."""
    rng = np.random.default_rng(seed)
    t0 = 1.6e9
    gempa = []
    for k in range(600):
        gempa.append({
            "id": f"usgs:bg{k}", "t": t0 + rng.uniform(0, 10 * TAHUN),
            "lat": rng.uniform(-10, 5), "lon": rng.uniform(95, 140),
            "mag": round(4.5 + rng.exponential(1 / np.log(10)), 1),
        })
    tu = t0 + 5 * TAHUN
    gempa.append({"id": "usgs:utama", "t": tu, "lat": -2.0, "lon": 100.0, "mag": 7.5})
    for k in range(120):
        dt = (0.01 * ((1 - rng.uniform()) ** (-1 / 0.1) - 1)) * 86400  # Omori, p≈1.1
        dt = min(dt, 300 * 86400) + 60
        r = rng.exponential(25)
        ar = rng.uniform(0, 2 * np.pi)
        gempa.append({
            "id": f"usgs:af{k}", "t": tu + dt,
            "lat": -2.0 + r / 111 * np.sin(ar), "lon": 100.0 + r / 111 * np.cos(ar),
            "mag": round(min(4.5 + rng.exponential(1 / np.log(10)), 7.0), 1),
        })
    for e in gempa:
        e.update(waktu=iso(e["t"]), kedalaman=20.0, tipe_mag="mw", tempat="sintetis")
    return sorted(gempa, key=lambda e: e["t"])


class TesSumber(unittest.TestCase):
    def test_parse_usgs(self):
        g = usgs.parse((FIX / "usgs.geojson").read_bytes())
        self.assertEqual([e["id"] for e in g], ["usgs:us7000abcd", "usgs:us7000ef01"])  # ledakan tambang dibuang
        self.assertEqual(g[0]["lat"], -3.18)
        self.assertEqual(g[0]["kedalaman"], 15.0)

    def test_parse_bmkg(self):
        g = bmkg.parse((FIX / "bmkg_terkini.json").read_bytes())
        self.assertEqual(len(g), 2)  # entri rusak dilewati
        self.assertEqual(g[0]["kedalaman"], 12.0)
        self.assertEqual(g[0]["mag"], 5.3)
        self.assertEqual(len(bmkg.parse((FIX / "bmkg_auto.json").read_bytes())), 1)

    def test_url_usgs(self):
        from datetime import datetime, timezone
        u = usgs.url_query(datetime(2020, 1, 1, tzinfo=timezone.utc), datetime(2021, 1, 1, tzinfo=timezone.utc),
                           {"lat": [-11, 6], "lon": [95, 141]}, 4.5)
        self.assertIn("minmagnitude=4.5", u)
        self.assertIn("starttime=2020-01-01T00%3A00%3A00", u)


class TesKatalog(unittest.TestCase):
    def test_gabung(self):
        u = usgs.parse((FIX / "usgs.geojson").read_bytes())
        b = bmkg.parse((FIX / "bmkg_terkini.json").read_bytes())
        g = katalog.gabung(u, b, detik=30, km=50)
        self.assertEqual(len(g), 3)  # Ambon jadi satu, Mindanao (USGS) dan Simeulue (BMKG) terpisah
        ambon = next(e for e in g if e["id"] == "usgs:us7000abcd")
        self.assertEqual(ambon["sumber"], ["usgs", "bmkg"])
        self.assertEqual(ambon["selisih"]["detik"], 2.0)
        self.assertAlmostEqual(ambon["selisih"]["mag"], -0.1)

    def test_simpan_tidak_ganda(self):
        with tempfile.TemporaryDirectory() as d:
            g = usgs.parse((FIX / "usgs.geojson").read_bytes())
            self.assertEqual(katalog.simpan(Path(d), "usgs", g), 2)
            self.assertEqual(katalog.simpan(Path(d), "usgs", g), 0)
            self.assertEqual(len(katalog.muat(Path(d), "usgs")), 2)


class TesAnalisis(unittest.TestCase):
    def test_jarak(self):
        self.assertAlmostEqual(float(jarak_km(0, 0, 0, 1)), 111.19, places=1)

    def test_jendela_gk(self):
        L, T = gardner_knopoff.jendela(7.0)
        self.assertAlmostEqual(L, 70.3, delta=0.5)
        self.assertAlmostEqual(T, 915, delta=5)

    def test_zaliapin_menemukan_susulan(self):
        kat = katalog_sintetis()
        par = json.loads((AKAR / "config" / "analisis.json").read_text())["zaliapin"]
        h = zaliapin.jalankan(kat, par)
        self.assertIsNotNone(h["model_campuran"])
        susulan = {i for i, e in enumerate(kat) if e["id"].startswith("usgs:af")}
        latar = {i for i, e in enumerate(kat) if e["id"].startswith("usgs:bg")}
        terklaster = {r["anak"] for r in h["relasi"] if r["terklaster"]}
        self.assertGreater(len(susulan & terklaster) / len(susulan), 0.85)
        self.assertLess(len(latar & terklaster) / len(latar), 0.15)

    def test_gk_menemukan_susulan(self):
        kat = katalog_sintetis()
        h = gardner_knopoff.jalankan(kat)
        utama = next(i for i, e in enumerate(kat) if e["id"] == "usgs:utama")
        anak = {r["anak"] for r in h["relasi"] if r["induk"] == utama}
        susulan = {i for i, e in enumerate(kat) if e["id"].startswith("usgs:af")}
        self.assertGreater(len(susulan & anak) / len(susulan), 0.85)

    def test_penjaga_jarak(self):
        # Dua gempa besar berdekatan waktu tapi 3000 km: tidak boleh dikaitkan metode ruang-waktu.
        kat = [
            {"id": "a", "t": 0.0, "lat": 0.0, "lon": 95.0, "mag": 7.0},
            {"id": "b", "t": 3600.0, "lat": 0.0, "lon": 122.0, "mag": 6.0},
        ]
        par = json.loads((AKAR / "config" / "analisis.json").read_text())["zaliapin"]
        par = dict(par, log_eta0_bawaan=10.0)  # batas sengaja dilonggarkan
        r = zaliapin.jalankan(kat, par)["relasi"][0]
        self.assertTrue(r["di_luar_batas_jarak"])
        self.assertFalse(r["terklaster"])


class TesUjungKeUjung(unittest.TestCase):
    def test_analisis_dan_keluaran(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            katalog.simpan(d / "data", "usgs", katalog_sintetis())
            hasil = proses.analisis(AKAR / "config", d / "data")
            self.assertTrue(hasil["klaster"])
            besar = max(hasil["klaster"], key=lambda k: k["jumlah"])
            self.assertEqual(besar["gempa_terbesar"], "usgs:utama")
            self.assertIn("bukan prediksi", hasil["meta"]["peringatan"])
            berkas = proses.tulis_hasil(hasil, d / "unduh")
            nama = {b.name for b in berkas}
            self.assertEqual(nama, {"gempa.csv", "relasi.csv", "klaster.csv", "keterkaitan.geojson", "meta.json"})
            gj = json.loads((d / "unduh" / "keterkaitan.geojson").read_text())
            self.assertTrue(any(f["geometry"]["type"] == "LineString" for f in gj["features"]))


if __name__ == "__main__":
    unittest.main()


class TesSitus(unittest.TestCase):
    def test_bangun_situs(self):
        from gempa.situs import Situs, tempat
        self.assertEqual(tempat("12 km SSW of Ambon, Indonesia"), "12 km selatan-barat daya Ambon, Indonesia")
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            katalog.simpan(d / "data", "usgs", katalog_sintetis())
            hasil = proses.analisis(AKAR / "config", d / "data")
            n = Situs(hasil, d / "public", AKAR / "static", d / "data").tulis()
            self.assertGreater(n, 5)
            for f in ("index.html", "metodologi.html", "unduh.html", "klaster/index.html", "data/indeks.json",
                      "static/vendor/leaflet/leaflet.js", "static/peta.js"):
                self.assertTrue((d / "public" / f).exists(), f)
            besar = max(hasil["klaster"], key=lambda k: k["jumlah"])
            html = (d / "public" / "klaster" / f"{besar['id']}.html").read_text()
            self.assertIn("Bukan prediksi gempa", html)
            self.assertIn("M7,5", html)
            self.assertIn("susulan", html)
