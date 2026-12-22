"""Model ETAS ruang-waktu (Ogata 1998; Zhuang, Ogata & Vere-Jones 2002).

    λ(t,x,y) = μ u(x,y) + Σ_{t_i<t} A e^{α(m_i−m_c)} g(t−t_i) f(x−x_i, y−y_i | m_i)
    g(t)     = (p−1)/c · (1 + t/c)^(−p)                                  [hari⁻¹]
    f(r|m)   = (q−1)/(π σ_m) · (1 + r²/σ_m)^(−q),  σ_m = D² e^{γ(m−m_c)}   [km⁻²]
    u(x,y)   = kernel Gaussian (lebar h) dari gempa latar hasil Zaliapin    [km⁻²]

Parameter (μ, A, α, c, p, D, q, γ) diestimasi dengan kemungkinan maksimum (L-BFGS-B) pada
jendela pelatihan. Penyederhanaan yang didokumentasikan:
  - pasangan induk-anak dibatasi Δt ≤ T_maks dan r ≤ R_maks; kernel g dan f dipotong di batas itu
    dan dinormalisasi ulang (tanpa ini optimizer memanfaatkan ekor kernel yang terpotong, p → 1);
  - integral ruang kernel dianggap 1 (efek tepi wilayah diabaikan; wilayah konteks luas).
Keluaran per gempa: peluang dipicu = 1 − μu/λ, dan peluang tiap calon induk ρ_ij = suku_ij/λ_j.
"""
from __future__ import annotations

import numpy as np

from ..util import jarak_km

NAMA = ["mu", "A", "alpha", "c", "p", "D", "q", "gamma"]
AWAL = [None, 0.2, 1.5, 0.01, 1.1, 5.0, 1.7, 1.0]
BATAS = [(1e-4, 1e4), (1e-4, 10), (0.05, 4), (1e-5, 5), (0.5, 3), (0.3, 100), (1.001, 5), (0.01, 4)]


def pasangan(t_hari, lat, lon, anak_idx, t_maks, r_maks):
    """Daftar pasangan (i induk, j anak) dengan 0 < t_j − t_i ≤ t_maks dan r ≤ r_maks. Data urut waktu."""
    I, J, DT, R2 = [], [], [], []
    for j in anak_idx:
        a = np.searchsorted(t_hari, t_hari[j] - t_maks, "left")
        i = np.arange(a, j)
        if not len(i):
            continue
        dt = t_hari[j] - t_hari[i]
        ok = dt > 0
        i, dt = i[ok], dt[ok]
        r = jarak_km(lat[j], lon[j], lat[i], lon[i])
        ok = r <= r_maks
        I.append(i[ok]); J.append(np.full(ok.sum(), j)); DT.append(dt[ok]); R2.append(r[ok] ** 2)
    if not I:
        z = np.zeros(0)
        return z.astype(int), z.astype(int), z, z
    return np.concatenate(I), np.concatenate(J), np.concatenate(DT), np.concatenate(R2)


def kepadatan_latar(lat, lon, lat_bg, lon_bg, h_km, potong=20000):
    """u(x,y) dari kernel Gaussian 2D gempa latar (per km²)."""
    u = np.zeros(len(lat))
    if not len(lat_bg):
        return u
    for a in range(0, len(lat), 2000):
        b = slice(a, a + 2000)
        for c in range(0, len(lat_bg), potong):
            d = slice(c, c + potong)
            r = jarak_km(lat[b, None], lon[b, None], lat_bg[None, d], lon_bg[None, d])
            u[b] += np.exp(-0.5 * (r / h_km) ** 2).sum(1)
    return u / (2 * np.pi * h_km ** 2 * len(lat_bg))


def suku_picu(th, m_induk, dt, r2, mc, t_maks, r_maks):
    """Suku pemicuan. Kernel waktu dan ruang dinormalisasi ulang pada batas potong (Δt ≤ t_maks, r ≤ r_maks)
    supaya model konsisten dengan daftar pasangan yang dipotong."""
    mu, A, alpha, c, p, D, q, gamma = th
    sig = D ** 2 * np.exp(gamma * (m_induk - mc))
    Gt = 1 - (1 + t_maks / c) ** (1 - p)
    Fr = 1 - (1 + r_maks ** 2 / sig) ** (1 - q)
    return (A * np.exp(alpha * (m_induk - mc)) * (p - 1) / c * (1 + dt / c) ** (-p) / Gt
            * (q - 1) / (np.pi * sig) * (1 + r2 / sig) ** (-q) / Fr)


def neg_log_likelihood(th, d) -> float:
    """−log L. d: I, DT, R2, Jt (posisi anak di target), u_target, m (katalog penuh),
    t_int/m_int (gempa yang menyumbang integral), mc, T0, T1, t_maks."""
    mu, A, alpha, c, p, D, q, gamma = th
    # p < 1 sah karena kernel waktu dipotong dan dinormalisasi di t_maks; p = 1 tepat dihindari (bentuk 0/0).
    if not (0.5 < p < 3 and abs(p - 1) > 1e-6 and 1 < q < 5):
        return 1e12
    trig = suku_picu(th, d["m"][d["I"]], d["DT"], d["R2"], d["mc"], d["t_maks"], d["r_maks"])
    lam = mu * d["u_target"] + np.bincount(d["Jt"], weights=trig, minlength=len(d["u_target"]))
    if np.any(lam <= 0) or not np.all(np.isfinite(lam)):
        return 1e12
    sisa = np.minimum(d["T1"] - d["t_int"], d["t_maks"])
    awal = np.clip(d["T0"] - d["t_int"], 0, None)
    ok = sisa > awal

    def G(z):
        return 1 - (1 + z / c) ** (1 - p)

    integ = mu * (d["T1"] - d["T0"]) + np.sum(
        A * np.exp(alpha * (d["m_int"][ok] - d["mc"])) * (G(sisa[ok]) - G(awal[ok]))) / G(d["t_maks"])
    return float(integ - np.sum(np.log(lam)))


def latih(katalog, latar, par, t_akhir=None) -> dict:
    """Estimasi parameter. `latar`: bool per gempa (True = gempa latar menurut Zaliapin)."""
    from scipy.optimize import minimize

    t = np.array([e["t"] for e in katalog]) / 86400
    lat = np.array([e["lat"] for e in katalog]); lon = np.array([e["lon"] for e in katalog])
    m = np.array([e["mag"] for e in katalog]); mc = par["mag_lengkap"]
    T1 = t_akhir / 86400 if t_akhir else t[-1]
    T0 = T1 - par["tahun_pelatihan"] * 365.25
    target = np.nonzero((t >= T0) & (t <= T1))[0]
    if len(target) < par["n_min"]:
        raise ValueError(f"gempa pelatihan terlalu sedikit: {len(target)}")
    I, J, DT, R2 = pasangan(t, lat, lon, target, par["t_maks_hari"], par["r_maks_km"])
    pos = {j: k for k, j in enumerate(target)}
    bg = np.asarray(latar, bool)
    u_t = kepadatan_latar(lat[target], lon[target], lat[bg], lon[bg], par["lebar_kernel_km"])
    u_t = np.maximum(u_t, 1e-12)
    pakai = t <= T1
    d = {"m": m, "I": I, "DT": DT, "R2": R2, "Jt": np.array([pos[j] for j in J], int), "u_target": u_t,
         "t_int": t[pakai], "m_int": m[pakai], "mc": mc, "T0": T0, "T1": T1, "t_maks": par["t_maks_hari"], "r_maks": par["r_maks_km"]}

    def nll(x):
        return neg_log_likelihood(np.exp(x), d)

    awal = list(AWAL)
    awal[0] = 0.5 * len(target) / (T1 - T0)
    x0 = np.log(awal)
    batas = [(np.log(a), np.log(b)) for a, b in BATAS]
    batas[0] = (np.log(1e-4), np.log(len(target)))
    hasil = minimize(nll, x0, method="L-BFGS-B", bounds=batas, options={"maxiter": par["iterasi_maks"]})
    th = np.exp(hasil.x)
    n_cabang = float(th[1] * _rata_produktivitas(m[target], mc, th[2]))
    di_batas = [NAMA[k] for k, (x, (a, b)) in enumerate(zip(hasil.x, batas)) if min(x - a, b - x) < 0.01 * (b - a)]
    alasan = []
    if not hasil.success:
        alasan.append("optimasi tidak konvergen")
    if di_batas:
        alasan.append("parameter di batas: " + ", ".join(di_batas))
    if n_cabang >= 1:
        alasan.append(f"rasio percabangan {n_cabang:.2f} ≥ 1 (superkritis)")
    return {
        "andal": not alasan, "alasan_tidak_andal": alasan,
        "parameter": dict(zip(NAMA, map(float, th))),
        "log_likelihood": float(-hasil.fun),
        "konvergen": bool(hasil.success), "pesan": str(hasil.message),
        "n_pelatihan": int(len(target)), "n_pasangan": int(len(I)),
        "jendela": [float(T0 * 86400), float(T1 * 86400)],
        "rasio_cabang_perkiraan": n_cabang,
        "pengaturan": par,
    }


def _rata_produktivitas(m, mc, alpha):
    return float(np.mean(np.exp(alpha * (m - mc))))


def peluang(katalog, latar, model: dict, anak_idx) -> dict:
    """Hitung peluang dipicu dan peluang induk untuk gempa di anak_idx memakai parameter tersimpan."""
    par = model["pengaturan"]
    th = [model["parameter"][k] for k in NAMA]
    t = np.array([e["t"] for e in katalog]) / 86400
    lat = np.array([e["lat"] for e in katalog]); lon = np.array([e["lon"] for e in katalog])
    m = np.array([e["mag"] for e in katalog])
    anak_idx = np.asarray(anak_idx, int)
    I, J, DT, R2 = pasangan(t, lat, lon, anak_idx, par["t_maks_hari"], par["r_maks_km"])
    bg = np.asarray(latar, bool)
    u = np.maximum(kepadatan_latar(lat[anak_idx], lon[anak_idx], lat[bg], lon[bg], par["lebar_kernel_km"]), 1e-12)
    pos = np.full(len(katalog), -1); pos[anak_idx] = np.arange(len(anak_idx))
    trig = suku_picu(th, m[I], DT, R2, par["mag_lengkap"], par["t_maks_hari"], par["r_maks_km"])
    lam = th[0] * u + np.bincount(pos[J], weights=trig, minlength=len(anak_idx))
    rho = trig / lam[pos[J]]
    return {
        "p_dipicu": dict(zip(anak_idx.tolist(), (1 - th[0] * u / lam).tolist())),
        "pasangan": [(int(i), int(j), float(r), float(dt), float(np.sqrt(r2)))
                     for i, j, r, dt, r2 in zip(I, J, rho, DT, R2) if r >= par["rho_min"]],
    }
