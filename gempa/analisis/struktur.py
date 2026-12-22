"""Klasifikasi tektonik tiap gempa dan keterkaitan lewat struktur yang sama.

Klasifikasi (mengikuti logika Slab2 / Hayes dkk. 2018):
  - antarmuka   : di dalam poligon slab, |kedalaman - kedalaman slab| <= toleransi, slab <= batas antarmuka
                  (gempa di bidang kontak lempeng / megathrust)
  - intraslab   : di dalam poligon slab, berada di atau di bawah permukaan slab tetapi bukan antarmuka
  - lempeng_atas: di dalam poligon slab, jauh di atas permukaan slab (kerak lempeng atas)
  - kerak       : di luar slab, kedalaman <= batas kerak
  - dalam       : di luar slab, lebih dalam dari batas kerak
  - tak_tentu   : kedalaman tidak diketahui

Gempa kerak / lempeng atas dikaitkan ke jejak sesar aktif terdekat (jarak horizontal).

Relasi "struktur_sama": dua gempa M >= batas pada antarmuka zona subduksi yang sama, atau pada
segmen sesar yang sama, dan cukup dekat sepanjang struktur:
    jarak <= (L_rupture(M_i) + L_rupture(M_j)) / 2 + jarak_tambahan
Relasi ini menyatakan "berbagi struktur sumber", bukan "memicu"; pemicuan diuji di fase Coulomb/ETAS.
"""
from __future__ import annotations

import numpy as np

from ..util import jarak_km, panjang_rupture_km


def klasifikasi(katalog: list[dict], slab: list, sesar, par: dict) -> list[dict]:
    n = len(katalog)
    lat = np.array([e["lat"] for e in katalog], float)
    lon = np.array([e["lon"] for e in katalog], float)
    kd = np.array([np.nan if e.get("kedalaman") is None else e["kedalaman"] for e in katalog], float)

    zona = np.full(n, None, dtype=object)
    d_slab = np.full(n, np.nan)
    for s in slab:
        d = s.kedalaman(lat, lon)
        # Jika dua slab tumpang tindih, pilih yang permukaannya paling dekat dengan hiposenter.
        ganti = np.isfinite(d) & (~np.isfinite(d_slab) | (np.abs(kd - d) < np.abs(kd - d_slab)))
        zona[ganti] = s.zona
        d_slab[ganti] = d[ganti]

    tol, ant, kerak = par["toleransi_slab_km"], par["antarmuka_maks_km"], par["kerak_maks_km"]
    hasil = []
    for j in range(n):
        dz = kd[j] - d_slab[j]
        if not np.isfinite(kd[j]):
            kelas = "tak_tentu"
        elif zona[j] is not None:
            if abs(dz) <= tol and d_slab[j] <= ant:
                kelas = "antarmuka"
            elif dz < -tol:
                kelas = "lempeng_atas"
            else:
                kelas = "intraslab"
        else:
            kelas = "kerak" if kd[j] <= kerak else "dalam"
        info = {
            "kelas": kelas,
            "zona_slab": zona[j],
            "kedalaman_slab": None if not np.isfinite(d_slab[j]) else round(float(d_slab[j]), 1),
            "selisih_slab_km": None if not np.isfinite(dz) else round(float(dz), 1),
            "sesar_id": None, "sesar_nama": None, "sesar_jenis": None, "sesar_jarak_km": None,
        }
        if kelas in ("kerak", "lempeng_atas") and kd[j] <= kerak and sesar is not None:
            p, d = sesar.terdekat(lat[j], lon[j], par["sesar_maks_km"])
            if p:
                info.update(sesar_id=p["id"], sesar_nama=p.get("nama"), sesar_jenis=p.get("jenis"),
                            sesar_jarak_km=round(d, 1))
        hasil.append(info)
    return hasil


def kunci_struktur(info: dict) -> str | None:
    if info["kelas"] == "antarmuka":
        return f"slab:{info['zona_slab']}:antarmuka"
    if info["sesar_id"]:
        return f"sesar:{info['sesar_id']}"
    return None


def relasi_struktur(katalog: list[dict], info: list[dict], par: dict) -> list[dict]:
    """Pasangan (gempa lebih awal -> gempa kemudian) pada struktur yang sama."""
    m_min = par["mag_min_relasi"]
    per_kunci: dict[str, list[int]] = {}
    for j, e in enumerate(katalog):
        k = kunci_struktur(info[j])
        if k and e["mag"] >= m_min:
            per_kunci.setdefault(k, []).append(j)
    relasi = []
    for k, daftar in per_kunci.items():
        for a, j in enumerate(daftar):
            calon = []
            for i in reversed(daftar[:a]):  # dari yang paling baru
                d = float(jarak_km(katalog[i]["lat"], katalog[i]["lon"], katalog[j]["lat"], katalog[j]["lon"]))
                batas = (panjang_rupture_km(katalog[i]["mag"]) + panjang_rupture_km(katalog[j]["mag"])) / 2 \
                    + par["jarak_tambahan_km"]
                if d <= batas:
                    calon.append((i, d, batas))
                    if len(calon) >= par["maks_relasi_per_gempa"]:
                        break
            for i, d, batas in calon:
                relasi.append({
                    "induk": i, "anak": j, "struktur": k,
                    "jarak_km": d, "batas_km": batas,
                    "selang_hari": (katalog[j]["t"] - katalog[i]["t"]) / 86400,
                })
    return relasi
