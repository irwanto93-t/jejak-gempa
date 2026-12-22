import json
import tempfile
import unittest
from pathlib import Path

import h5py
import numpy as np

from gempa import geometri, katalog, proses
from gempa.analisis import struktur

AKAR = Path(__file__).resolve().parents[1]
PAR = json.loads((AKAR / "config" / "analisis.json").read_text())["struktur"]


def slab_sintetis(folder: Path):
    """Slab miring ala Sunda di selatan Jawa: kedalaman naik 1 km per 0.01° ke utara dari palung (8.5° LS)."""
    x = np.arange(105, 115.01, 0.05)
    y = np.arange(-10, -4.99, 0.05)
    z = -np.clip((y[:, None] + 8.5) * 100, 0, None) * np.ones_like(x)[None, :]  # negatif ala Slab2
    z[y < -8.5] = np.nan
    buf = tempfile.NamedTemporaryFile(suffix=".grd", delete=False)
    with h5py.File(buf.name, "w") as f:
        f["x"], f["y"], f["z"] = x, y[::-1], z[::-1]  # urutan y menurun, seperti sebagian grid GMT
    clp = "\n".join(f"{a},{b}" for a, b in [(105, -8.5), (115, -8.5), (115, -5), (105, -5), (105, -8.5)])
    geometri.ubah_slab2(Path(buf.name), clp, folder, "sum")


def gempa(id, t, lat, lon, kd, m):
    return {"id": id, "t": t, "waktu": "", "lat": lat, "lon": lon, "kedalaman": kd, "mag": m,
            "tipe_mag": "mw", "tempat": ""}


class TesGeometri(unittest.TestCase):
    def test_poligon(self):
        p = np.array([[0, 0], [2, 0], [2, 2], [0, 2]], float)
        self.assertEqual(geometri.di_poligon([1, 3], [1, 1], p).tolist(), [True, False])

    def test_slab(self):
        with tempfile.TemporaryDirectory() as d:
            slab_sintetis(Path(d))
            s = geometri.muat_slab(Path(d))[0]
            self.assertAlmostEqual(float(s.kedalaman([-8.0], [110.0])[0]), 50.0, delta=0.5)
            self.assertTrue(np.isnan(s.kedalaman([-4.0], [110.0])[0]))

    def test_sesar_gem(self):
        data = {"features": [
            {"geometry": {"type": "LineString", "coordinates": [[100.0, -1.0], [100.5, 0.0]]},
             "properties": {"catalog_id": "A1", "name": "Sesar Uji", "slip_type": "Dextral"}},
            {"geometry": {"type": "LineString", "coordinates": [[10.0, 50.0], [11.0, 50.0]]},
             "properties": {"catalog_id": "JAUH", "slip_type": "Normal"}},
        ]}
        with tempfile.TemporaryDirectory() as d:
            n = geometri.tulis_sesar_gem(data, {"lat": [-25, 25], "lon": [85, 165]}, Path(d) / "sesar_gem.geojson")
            self.assertEqual(n, 1)
            s = geometri.muat_sesar(Path(d))
            p, jarak = s.terdekat(-0.5, 100.3, 20)
            self.assertEqual(p["nama"], "Sesar Uji")
            self.assertLess(jarak, 10)
            self.assertEqual(s.terdekat(-0.5, 102.0, 20), (None, None))


class TesStruktur(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        slab_sintetis(Path(self.tmp.name))
        self.slab = geometri.muat_slab(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_kelas(self):
        kat = [
            gempa("a", 0, -8.0, 110, 48, 6),    # slab 50 km -> antarmuka
            gempa("b", 1, -6.0, 110, 250, 6),   # slab 250 km -> intraslab
            gempa("c", 2, -6.0, 110, 10, 6),    # jauh di atas slab -> lempeng atas
            gempa("d", 3, 0.0, 120, 15, 6),     # di luar slab -> kerak
            gempa("e", 4, 0.0, 120, 300, 6),    # di luar slab, dalam
            gempa("f", 5, -8.0, 110, None, 6),  # kedalaman tak diketahui
        ]
        kelas = [i["kelas"] for i in struktur.klasifikasi(kat, self.slab, None, PAR)]
        self.assertEqual(kelas, ["antarmuka", "intraslab", "lempeng_atas", "kerak", "dalam", "tak_tentu"])

    def test_relasi_antarmuka(self):
        hari = 86400
        kat = [
            gempa("lama", 0, -8.0, 108.0, 50, 7.8),
            gempa("kecil", 10 * hari, -8.0, 108.2, 50, 5.0),       # di bawah M6: tidak dikaitkan
            gempa("dekat", 400 * hari, -8.0, 109.5, 50, 7.0),      # 165 km: dalam batas
            gempa("jauh", 800 * hari, -8.0, 114.5, 50, 6.2),       # >500 km: di luar batas
        ]
        info = struktur.klasifikasi(kat, self.slab, None, PAR)
        rel = {(kat[r["induk"]]["id"], kat[r["anak"]]["id"]) for r in struktur.relasi_struktur(kat, info, PAR)}
        self.assertIn(("lama", "dekat"), rel)
        self.assertFalse(any("kecil" in p or "jauh" in p for p in rel))

    def test_ujung_ke_ujung(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            slab_sintetis(d / "data" / "geometri" / "slab2")
            hari = 86400
            katalog.simpan(d / "data", "usgs", [
                dict(gempa("usgs:a", 1.6e9, -8.0, 108.0, 50, 7.8), waktu="2020-09-13T12:26:40Z"),
                dict(gempa("usgs:b", 1.6e9 + 900 * hari, -8.0, 109.5, 50, 7.0), waktu="2023-03-02T12:26:40Z"),
            ])
            h = proses.analisis(AKAR / "config", d / "data")
            self.assertEqual(h["meta"]["geometri"]["slab2"], ["sum"])
            self.assertEqual({g["kelas"] for g in h["gempa"]}, {"antarmuka"})
            self.assertTrue(any(r["metode"] == "struktur_sama" for r in h["relasi"]))


if __name__ == "__main__":
    unittest.main()
