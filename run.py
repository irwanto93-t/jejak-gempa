#!/usr/bin/env python3
"""Perintah jejak-gempa:
  python run.py ambil                          ambil data terbaru USGS + BMKG ke data/
  python run.py ambil-historis [MULAI] [AKHIR] isi arsip USGS (bawaan: sejak 1973)
  python run.py ambil-geometri                 unduh Slab2 + sesar GEM ke data/geometri/
  python run.py analisis                       hitung keterkaitan, tulis ke public/unduh/
"""
import sys
from pathlib import Path

from gempa import proses

AKAR = Path(__file__).resolve().parent
CONFIG, DATA, PUBLIK = AKAR / "config", AKAR / "data", AKAR / "public"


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
    if cmd == "ambil-geometri":
        h = proses.ambil_geometri(CONFIG, DATA)
        print(f"Slab2 diubah: {', '.join(h['diubah']) or '-'} · tidak ditemukan: {', '.join(h['tidak_ada']) or '-'}")
        print(f"Segmen sesar GEM: {h.get('sesar_gem', 0)}")
        for g in h["galat"]:
            print(f"  ! {g}")
        return 0 if h["diubah"] or h.get("sesar_gem") else 1
    if cmd == "analisis":
        hasil = proses.analisis(CONFIG, DATA)
        berkas = proses.tulis_hasil(hasil, PUBLIK / "unduh")
        m = hasil["meta"]
        print(f"Dianalisis: {m['jumlah_gempa_dianalisis']} gempa · log10 eta0 = {m['log_eta0']} · "
              f"relasi: {len(hasil['relasi'])} · klaster: {len(hasil['klaster'])}")
        for b in berkas:
            print(f"  {b.relative_to(AKAR)}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
