"""Perubahan tegangan Coulomb (ΔCFS) dari gempa sumber ke gempa sesudahnya.

Dislokasi dihitung dengan solusi segitiga di setengah-ruang elastis homogen
(Nikkhoo & Walter 2015, implementasi `cutde`). Bidang sesar sumber berupa persegi panjang
(dua segitiga) dengan slip seragam:
    - mekanisme (strike, dip, rake) dari moment tensor USGS/GCMT
    - ukuran: Strasser dkk. (2010) untuk antarmuka subduksi, Wells & Coppersmith (1994) untuk lainnya
    - slip = M0 / (μ L W), M0 = 10^(1.5 Mw + 9.1) N·m
    - pusat bidang di hiposenter (atau kedalaman centroid bila ada)
ΔCFS = Δτ (searah slip penerima) + μ' Δσn (positif = tarikan/unclamping), dengan μ' = 0,4.

Bidang nodal mana yang sebenarnya pecah tidak selalu diketahui. Untuk sumber antarmuka dipakai
bidang yang lebih landai; untuk lainnya kedua bidang dihitung. Penerima yang punya mekanisme
dihitung untuk kedua bidang nodalnya; yang tidak punya diasumsikan bermekanisme sama dengan sumber.
Arah perambatan rupture juga tidak diketahui (hiposenter bisa di tengah atau di ujung bidang; mis. gempa
Aceh 2004 merambat ±1.300 km ke utara dari episenternya). Untuk rupture ≥ L_min_ambigu_km bidang dihitung
di tiga posisi: berpusat di hiposenter, dan bergeser L/2 searah / berlawanan strike.
Kelas "naik"/"turun" hanya diberikan bila semua kombinasi bertanda sama dan melewati ambang.

Rujukan: King, Stein & Lin (1994) BSSA 84; Stein (1999) Nature 402; Toda dkk. (2005) JGR 110.
"""
from __future__ import annotations

import os

import numpy as np

from ..util import jarak_km

os.environ.setdefault("CUTDE_USE_BACKEND", "cpp")

MU_MPA = 3.0e4      # modulus geser 30 GPa
NU = 0.25           # rasio Poisson


def vektor_bidang(strike: float, dip: float, rake: float):
    """Vektor satuan ENU (x=timur, y=utara, z=atas): arah strike, arah turun-dip, normal (FW->HW), slip HW."""
    f, d, r = np.radians([strike, dip, rake])
    s = np.array([np.sin(f), np.cos(f), 0.0])
    dh = np.array([np.cos(f), -np.sin(f), 0.0])
    turun = np.cos(d) * dh + np.array([0.0, 0.0, -np.sin(d)])
    n = np.cross(turun, s)
    slip = np.cos(r) * s - np.sin(r) * turun
    return s, turun, n, slip


def ukuran_rupture(m: float, antarmuka: bool) -> tuple[float, float]:
    """Panjang dan lebar rupture (km)."""
    if antarmuka:  # Strasser, Arango & Bommer (2010), interface
        return 10 ** (-2.477 + 0.585 * m), 10 ** (-0.882 + 0.351 * m)
    return 10 ** (-2.44 + 0.59 * m), 10 ** (-1.01 + 0.32 * m)  # Wells & Coppersmith (1994), semua jenis


def segitiga_sumber(kedalaman: float, strike, dip, L, W, geser: float = 0.0):
    """Dua segitiga (km, z negatif ke bawah) berpusat di (0,0,-kedalaman), digeser `geser`·L/2 searah strike.

    geser = 0: rupture bilateral (hiposenter di tengah); +1/−1: rupture unilateral searah/berlawanan strike
    (hiposenter di ujung bidang)."""
    s, turun, n, _ = vektor_bidang(strike, dip, 0)
    pusat = np.array([0.0, 0.0, -kedalaman]) + s * geser * L / 2
    atas = pusat - turun * W / 2
    if atas[2] > -0.5 and turun[2] < -1e-6:  # jangan menembus permukaan: geser ke bawah sepanjang dip
        pusat = pusat + turun * ((-0.5 - atas[2]) / turun[2])
    a = pusat - s * L / 2 - turun * W / 2
    b = pusat + s * L / 2 - turun * W / 2
    c = pusat + s * L / 2 + turun * W / 2
    d = pusat - s * L / 2 + turun * W / 2
    return np.array([[a, b, c], [a, c, d]]), n


def _koefisien_slip(tris, n, slip_global):
    """Ubah vektor slip global (HW relatif FW) menjadi komponen lokal cutde tiap segitiga.

    Tidak bergantung pada konvensi internal cutde: lompatan perpindahan melintasi bidang
    (sisi +n dikurangi sisi -n) untuk tiap komponen lokal satuan diukur langsung.
    """
    import cutde.halfspace as hs

    pusat = tris.mean(axis=1)
    eps = 1e-4 * np.linalg.norm(tris[0, 1] - tris[0, 0])
    obs = np.concatenate([pusat + eps * n, pusat - eps * n])
    u = hs.disp_matrix(obs, tris, NU)  # (2M, 3, M, 3)
    m = len(tris)
    koef = np.zeros((m, 3))
    for k in range(m):
        B = u[k, :, k, :] - u[m + k, :, k, :]  # kolom: lompatan untuk komponen lokal satuan
        koef[k] = np.linalg.solve(B, slip_global)
    return koef


def tegangan(obs, tris, koef):
    """Tensor tegangan (MPa) di titik obs, bentuk (N, 3, 3)."""
    import cutde.halfspace as hs

    e6 = np.einsum("nimj,mj->ni", hs.strain_matrix(obs, tris, NU), koef)  # xx yy zz xy xz yz
    e = np.zeros((len(obs), 3, 3))
    e[:, 0, 0], e[:, 1, 1], e[:, 2, 2] = e6[:, 0], e6[:, 1], e6[:, 2]
    e[:, 0, 1] = e[:, 1, 0] = e6[:, 3]
    e[:, 0, 2] = e[:, 2, 0] = e6[:, 4]
    e[:, 1, 2] = e[:, 2, 1] = e6[:, 5]
    lam = 2 * MU_MPA * NU / (1 - 2 * NU)
    tr = np.trace(e, axis1=1, axis2=2)
    return lam * tr[:, None, None] * np.eye(3) + 2 * MU_MPA * e


def dcfs(sig, strike, dip, rake, gesekan=0.4):
    """ΔCFS (MPa) pada bidang penerima untuk tiap tensor tegangan."""
    _, _, n, slip = vektor_bidang(strike, dip, rake)
    t = sig @ n  # traksi pada bidang bernormal n (n mengarah dari FW ke HW)
    sn = t @ n   # tegangan normal, positif = tarikan (unclamping)
    tau = t @ slip  # tegangan geser searah slip; tanda dikunci uji stress drop di tests/test_coulomb.py
    return tau + gesekan * sn


def jalankan(katalog: list[dict], info: list[dict], mekanisme: dict, par: dict) -> list[dict]:
    """Hitung ΔCFS dari setiap sumber M >= mag_min_sumber yang punya mekanisme ke gempa sesudahnya."""
    t = np.array([e["t"] for e in katalog])
    lat = np.array([e["lat"] for e in katalog])
    lon = np.array([e["lon"] for e in katalog])
    kd = np.array([np.nan if e.get("kedalaman") is None else e["kedalaman"] for e in katalog])
    ambang = par["ambang_bar"] / 10  # MPa
    relasi = []
    for i, e in enumerate(katalog):
        mek = mekanisme.get(e["id"])
        if not mek or e["mag"] < par["mag_min_sumber"] or not np.isfinite(kd[i]):
            continue
        antarmuka = bool(info) and info[i]["kelas"] == "antarmuka"
        L, W = ukuran_rupture(e["mag"], antarmuka)
        bidang = [mek["bidang1"], mek["bidang2"]]
        if antarmuka:
            bidang = [min(bidang, key=lambda b: b[1])]
        jangkau = min(max(par["faktor_jangkau"] * L, par["jangkau_min_km"]), par["jangkau_maks_km"])
        jendela = t[i] + par["selang_maks_tahun"] * 365.25 * 86400
        j = np.nonzero((t > t[i]) & (t <= jendela) & np.isfinite(kd))[0]
        if not len(j):
            continue
        r = jarak_km(lat[i], lon[i], lat[j], lon[j])
        j, r = j[r <= jangkau], r[r <= jangkau]
        if not len(j):
            continue
        kx = 111.195 * np.cos(np.radians(lat[i]))
        dlon = (lon[j] - lon[i] + 180) % 360 - 180
        obs = np.column_stack([dlon * kx, (lat[j] - lat[i]) * 111.195, -kd[j]])
        kedalaman = mek.get("kedalaman_centroid") or kd[i]
        m0 = 10 ** (1.5 * e["mag"] + 9.1)
        slip_km = m0 / (MU_MPA * 1e6 * L * W * 1e6) / 1000
        nilai = []  # per kombinasi: array ΔCFS (MPa) untuk semua penerima
        # Arah perambatan rupture tidak diketahui: untuk rupture panjang hitung tiga posisi bidang.
        posisi = (0.0, 1.0, -1.0) if L >= par["L_min_ambigu_km"] else (0.0,)
        for b, geser in ((b, g) for b in bidang for g in posisi):
            tris, n = segitiga_sumber(kedalaman, b[0], b[1], L, W, geser)
            koef = _koefisien_slip(tris, n, vektor_bidang(*b)[3] * slip_km)
            sig = tegangan(obs, tris, koef)
            for k, jj in enumerate(j):
                mr = mekanisme.get(katalog[jj]["id"])
                penerima = [mr["bidang1"], mr["bidang2"]] if mr else [b]
                vals = [float(dcfs(sig[k:k + 1], *p, gesekan=par["gesekan_efektif"])[0]) for p in penerima]
                if len(nilai) <= k:
                    nilai.append([])
                nilai[k].extend(vals)
        for k, jj in enumerate(j):
            v = np.array(nilai[k])
            if np.all(v >= ambang):
                kelas = "naik"
            elif np.all(v <= -ambang):
                kelas = "turun"
            elif np.all(np.abs(v) < ambang):
                kelas = "kecil"
            else:
                kelas = "campuran"
            if kelas == "kecil":
                continue
            relasi.append({
                "induk": i, "anak": int(jj),
                "jarak_km": float(r[k]),
                "selang_hari": float((t[jj] - t[i]) / 86400),
                "dcfs_bar": float(np.median(v) * 10),
                "dcfs_min_bar": float(v.min() * 10), "dcfs_maks_bar": float(v.max() * 10),
                "kelas_coulomb": kelas,
                "mekanisme_penerima": "sendiri" if mekanisme.get(katalog[jj]["id"]) else "diasumsikan_sama_sumber",
                "L_km": L, "W_km": W, "slip_m": slip_km * 1000,
            })
    return relasi
