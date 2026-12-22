#!/usr/bin/env python3
"""Perintah jejak-gempa:
  python run.py ambil                          ambil data terbaru USGS + BMKG ke data/
  python run.py ambil-historis [MULAI] [AKHIR] isi arsip USGS (bawaan: sejak 1973)
  python run.py ambil-mekanisme [BATAS]        ambil mekanisme fokus USGS (M>=5.5) yang belum ada
  python run.py ambil-geometri                 unduh Slab2 + sesar GEM ke data/geometri/
  python run.py latih-etas                     estimasi parameter ETAS (mingguan) ke data/etas.json
  python run.py analisis                       hitung keterkaitan, bangun situs ke public/
"""
import sys
from pathlib import Path

from gempa import proses
from gempa.situs import Situs

AKAR = Path(__file__).resolve().parent
CONFIG, DATA, PUBLIK, STATIS = AKAR / "config", AKAR / "data", AKAR / "public", AKAR / "static"


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "ambil":
        h = proses.ambil(CONFIG, DATA)
        print(f"USGS baru: {h['usgs_baru']} · BMKG baru: {h['bmkg_baru']}")
        for g in h["galat"]:
            print(f"  ! {g}")
        # Gagal total dianggap error agar terlihat di GitHub Actions.
        return 1 if len(h["galat"]) >= 4 else 0
    if cmd == "ambil-historis":
        h = proses.ambil_historis(CONFIG, DATA, *argv[2:4])
        print(f"Gempa baru di arsip: {h['baru']}")
        return 0
    if cmd == "ambil-mekanisme":
        h = proses.ambil_mekanisme(CONFIG, DATA, int(argv[2]) if len(argv) > 2 else None)
        print(f"Dicek: {h['dicek']} · punya mekanisme (total arsip): {h['ada']} · galat: {h['galat']}")
        for g in h["contoh_galat"]:
            print(f"  ! {g}")
        return 0
    if cmd == "ambil-geometri":
        h = proses.ambil_geometri(CONFIG, DATA)
        print(f"Slab2 diubah: {', '.join(h['diubah']) or '-'} · tidak ditemukan: {', '.join(h['tidak_ada']) or '-'}")
        print(f"Segmen sesar GEM: {h.get('sesar_gem', 0)}")
        for g in h["galat"]:
            print(f"  ! {g}")
        return 0 if h["diubah"] or h.get("sesar_gem") else 1
    if cmd == "latih-etas":
        h = proses.latih_etas(CONFIG, DATA)
        print(f"ETAS: konvergen={h['konvergen']} n={h['n_pelatihan']} logL={h['log_likelihood']:.1f}")
        for k, v in h["parameter"].items():
            print(f"  {k:6} = {v:.4g}")
        return 0 if h["konvergen"] else 1
    if cmd == "analisis":
        hasil = proses.analisis(CONFIG, DATA)
        berkas = proses.tulis_hasil(hasil, PUBLIK / "unduh")
        n = Situs(hasil, PUBLIK, STATIS, DATA).tulis()
        m = hasil["meta"]
        print(f"Dianalisis: {m['jumlah_gempa_dianalisis']} gempa · log10 eta0 = {m['log_eta0']} · "
              f"relasi: {len(hasil['relasi'])} · klaster: {len(hasil['klaster'])} · {n} halaman/berkas situs")
        for b in berkas:
            print(f"  {b.relative_to(AKAR)}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
