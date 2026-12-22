import json
import unittest
from pathlib import Path

import numpy as np

from gempa import usgs
from gempa.analisis import coulomb as C
from gempa.analisis import etas
from tests.sim_etas import simulasi

AKAR = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures"


def _sumber(st, dp, rk, m=7.0, kd=20.0):
    L, W = C.ukuran_rupture(m, False)
    tris, n = C.segitiga_sumber(kd, st, dp, L, W)
    k = C._koefisien_slip(tris, n, C.vektor_bidang(st, dp, rk)[3] * 2.0 / 1000)
    return tris, n, k, L


class TesCoulomb(unittest.TestCase):
    def test_vektor_bidang(self):
        s, turun, n, slip = C.vektor_bidang(0, 30, 90)  # strike utara, dip ke timur, sesar naik
        np.testing.assert_allclose(s, [0, 1, 0], atol=1e-12)
        self.assertGreater(n[2], 0)        # normal mengarah ke hanging wall (atas)
        self.assertGreater(n[0], 0)        # hanging wall di timur
        self.assertGreater(slip[2], 0)     # sesar naik: HW bergerak ke atas

    def test_lompatan_sama_dengan_slip(self):
        import cutde.halfspace as hs
        tris, n, k, _ = _sumber(0, 30, 90)
        p = tris.mean(axis=(0, 1))
        u = np.einsum("nimj,mj->ni", hs.disp_matrix(np.array([p + 0.01 * n, p - 0.01 * n]), tris, C.NU), k)
        np.testing.assert_allclose((u[0] - u[1]) * 1000, C.vektor_bidang(0, 30, 90)[3] * 2, atol=0.01)

    def test_stress_drop_dan_ujung(self):
        """Tanda ΔCFS: turun di pusat rupture (stress drop), naik di perpanjangan sepanjang strike."""
        for st, dp, rk in [(0, 30, 90), (45, 90, 0), (120, 60, -90), (300, 15, 110)]:
            tris, n, k, L = _sumber(st, dp, rk)
            c = tris.mean(axis=(0, 1))
            pusat = C.dcfs(C.tegangan((c + 0.05 * n)[None], tris, k), st, dp, rk)[0] * 10
            ujung = C.dcfs(C.tegangan((c + C.vektor_bidang(st, dp, rk)[0] * L * 0.8)[None], tris, k), st, dp, rk)[0] * 10
            self.assertLess(pusat, -10, (st, dp, rk))
            self.assertGreater(ujung, 0.5, (st, dp, rk))

    def test_tidak_menembus_permukaan(self):
        L, W = C.ukuran_rupture(8.0, True)
        tris, _ = C.segitiga_sumber(5.0, 0, 20, L, W)
        self.assertLessEqual(tris[..., 2].max(), -0.5 + 1e-9)

    def test_geser_arah_rupture(self):
        L, W = C.ukuran_rupture(8.5, True)
        t0, _ = C.segitiga_sumber(30, 0, 15, L, W, 0)
        t1, _ = C.segitiga_sumber(30, 0, 15, L, W, 1)
        self.assertAlmostEqual(t1.mean(axis=(0, 1))[1] - t0.mean(axis=(0, 1))[1], L / 2, places=6)  # strike = utara

    def test_jalankan(self):
        par = json.loads((AKAR / "config" / "analisis.json").read_text())["coulomb"]
        hari = 86400
        kat = [
            {"id": "a", "t": 0, "lat": 0.0, "lon": 120.0, "kedalaman": 15, "mag": 7.0},
            {"id": "ujung", "t": 30 * hari, "lat": 0.45, "lon": 120.0, "kedalaman": 15, "mag": 5.0},
            {"id": "jauh", "t": 40 * hari, "lat": 10.0, "lon": 120.0, "kedalaman": 15, "mag": 5.0},
        ]
        mek = {"a": {"bidang1": [0, 90, 0], "bidang2": [90, 90, 180]}}
        r = C.jalankan(kat, [], mek, par)
        anak = {kat[x["anak"]]["id"]: x for x in r}
        self.assertNotIn("jauh", anak)
        self.assertIn("ujung", anak)
        # Bidang 1 (strike utara) memberi kenaikan di ujung utara; bidang 2 tidak -> kelas jujur "campuran"/"naik".
        self.assertIn(anak["ujung"]["kelas_coulomb"], ("naik", "campuran"))

    def test_parse_mekanisme(self):
        isi = json.dumps({"properties": {"products": {"moment-tensor": [{"source": "us", "properties": {
            "nodal-plane-1-strike": "300", "nodal-plane-1-dip": "12", "nodal-plane-1-rake": "95",
            "nodal-plane-2-strike": "115", "nodal-plane-2-dip": "78", "nodal-plane-2-rake": "89",
            "scalar-moment": "4e20", "derived-depth": "25"}}]}}}).encode()
        m = usgs.parse_mekanisme(isi)
        self.assertEqual(m["bidang1"], [300, 12, 95])
        self.assertEqual(m["kedalaman_centroid"], 25)
        self.assertIsNone(usgs.parse_mekanisme(b'{"properties":{"products":{}}}'))


class TesETAS(unittest.TestCase):
    def test_pemulihan_parameter(self):
        th = [0.3, 0.25, 1.6, 0.02, 1.15, 4.0, 1.8, 1.0]
        kat = simulasi(th, hari=3650, seed=3)
        par = {"mag_lengkap": 4.5, "tahun_pelatihan": 10, "n_min": 100, "t_maks_hari": 365, "r_maks_km": 500,
               "lebar_kernel_km": 50, "iterasi_maks": 300, "rho_min": 0.1}
        h = etas.latih(kat, [e["latar"] for e in kat], par)
        p = h["parameter"]
        self.assertTrue(h["konvergen"])
        self.assertAlmostEqual(p["p"], 1.15, delta=0.1)
        self.assertAlmostEqual(p["alpha"], 1.6, delta=0.3)
        self.assertAlmostEqual(p["mu"], 0.3, delta=0.08)
        # Peluang dipicu harus membedakan gempa latar dan turunan.
        pel = etas.peluang(kat, [e["latar"] for e in kat], h, range(len(kat)))["p_dipicu"]
        latar = np.mean([pel[i] for i, e in enumerate(kat) if e["latar"]])
        turunan = np.mean([pel[i] for i, e in enumerate(kat) if not e["latar"]])
        self.assertLess(latar, 0.4)
        self.assertGreater(turunan, 0.7)


if __name__ == "__main__":
    unittest.main()
