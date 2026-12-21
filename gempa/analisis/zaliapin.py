"""Analisis tetangga terdekat Zaliapin & Ben-Zion (2013).

Untuk tiap gempa j dicari induk i (gempa lebih awal) dengan jarak ruang-waktu-magnitudo terkecil:

    eta_ij = t_ij * r_ij^df * 10^(-b * m_i)     (t dalam tahun, r dalam km)

dipecah menjadi T = t * 10^(-q b m_i) dan R = r^df * 10^(-(1-q) b m_i), sehingga eta = T * R.
Sebaran log10(eta) biasanya bimodal: mode kecil = gempa terklaster (susulan/pendahuluan),
mode besar = gempa latar. Batas eta0 diambil dari campuran dua Gaussian (EM);
skor = peluang posterior termasuk mode terklaster.

Rujukan:
- Zaliapin, I., & Ben-Zion, Y. (2013). Earthquake clusters in southern California I. JGR 118, 2847–2864.
- Zaliapin, I., Gabrielov, A., Keilis-Borok, V., & Wong, H. (2008). Clustering analysis of seismicity
  and aftershock identification. PRL 101, 018501.
"""
from __future__ import annotations

import numpy as np

from ..util import DETIK_PER_TAHUN, jarak_km, panjang_rupture_km


def tetangga_terdekat(t, lat, lon, m, b=1.0, df=1.6, q=0.5, jarak_min_km=0.1):
    """Kembalikan array (induk, log_eta, log_T, log_R, jarak_km, selang_tahun). Data harus urut waktu.

    induk = -1 untuk gempa pertama.
    """
    n = len(t)
    induk = np.full(n, -1, dtype=np.int64)
    log_eta = np.full(n, np.nan)
    log_T = np.full(n, np.nan)
    log_R = np.full(n, np.nan)
    jarak = np.full(n, np.nan)
    selang = np.full(n, np.nan)
    tt = np.asarray(t, float) / DETIK_PER_TAHUN
    lat, lon, m = (np.asarray(x, float) for x in (lat, lon, m))
    for j in range(1, n):
        dt = tt[j] - tt[:j]
        ok = dt > 0
        if not ok.any():
            continue
        r = np.maximum(jarak_km(lat[j], lon[j], lat[:j], lon[:j]), jarak_min_km)
        with np.errstate(divide="ignore"):
            le = np.where(ok, np.log10(np.where(ok, dt, 1)) + df * np.log10(r) - b * m[:j], np.inf)
        i = int(np.argmin(le))
        if not np.isfinite(le[i]):
            continue
        induk[j] = i
        log_eta[j] = le[i]
        log_T[j] = np.log10(dt[i]) - q * b * m[i]
        log_R[j] = df * np.log10(r[i]) - (1 - q) * b * m[i]
        jarak[j] = r[i]
        selang[j] = dt[i]
    return induk, log_eta, log_T, log_R, jarak, selang


def campuran_dua_gaussian(x, iterasi=300):
    """EM untuk dua Gaussian 1-D. Kembalikan (bobot, rerata, simpangan) urut dari rerata terkecil."""
    x = np.asarray(x, float)
    w = np.array([0.5, 0.5])
    mu = np.quantile(x, [0.2, 0.8])
    sd = np.array([x.std(), x.std()]) / 2 + 1e-6
    for _ in range(iterasi):
        pdf = w / (sd * np.sqrt(2 * np.pi)) * np.exp(-0.5 * ((x[:, None] - mu) / sd) ** 2)
        tot = pdf.sum(1, keepdims=True) + 1e-300
        g = pdf / tot
        nk = g.sum(0) + 1e-12
        w_baru = nk / len(x)
        mu_baru = (g * x[:, None]).sum(0) / nk
        sd_baru = np.sqrt((g * (x[:, None] - mu_baru) ** 2).sum(0) / nk) + 1e-6
        selesai = np.allclose(mu, mu_baru, atol=1e-7) and np.allclose(sd, sd_baru, atol=1e-7)
        w, mu, sd = w_baru, mu_baru, sd_baru
        if selesai:
            break
    urut = np.argsort(mu)
    return w[urut], mu[urut], sd[urut]


def _posterior_klaster(x, w, mu, sd):
    pdf = w / (sd * np.sqrt(2 * np.pi)) * np.exp(-0.5 * ((np.asarray(x)[:, None] - mu) / sd) ** 2)
    return pdf[:, 0] / (pdf.sum(1) + 1e-300)


def batas_eta(log_eta, bawaan=-5.0, n_min=200):
    """Tentukan log10(eta0) dan model campuran. Jika data sedikit atau tidak bimodal, pakai bawaan."""
    x = log_eta[np.isfinite(log_eta)]
    if len(x) < n_min:
        return bawaan, None
    w, mu, sd = campuran_dua_gaussian(x)
    if mu[1] - mu[0] < 1.0 or w.min() < 0.02:
        return bawaan, None
    grid = np.linspace(mu[0], mu[1], 2001)
    p = _posterior_klaster(grid, w, mu, sd)
    eta0 = float(grid[np.argmin(np.abs(p - 0.5))])
    return eta0, {"bobot": w.tolist(), "rerata": mu.tolist(), "simpangan": sd.tolist()}


def jalankan(katalog: list[dict], param: dict) -> dict:
    """katalog: daftar gempa urut waktu (sudah difilter magnitudo lengkap)."""
    t = [e["t"] for e in katalog]
    lat = [e["lat"] for e in katalog]
    lon = [e["lon"] for e in katalog]
    m = np.array([e["mag"] for e in katalog], float)
    induk, le, lT, lR, r, dt = tetangga_terdekat(
        t, lat, lon, m, param["b"], param["df"], param["q"], param["jarak_min_km"])
    eta0, model = batas_eta(le, param["log_eta0_bawaan"])
    if model:
        skor = _posterior_klaster(np.nan_to_num(le, nan=99), np.array(model["bobot"]),
                                  np.array(model["rerata"]), np.array(model["simpangan"]))
    else:  # tanpa model campuran: skor logistik sederhana di sekitar eta0
        skor = 1 / (1 + 10 ** (np.nan_to_num(le, nan=99) - eta0))
    bj = param["batas_jarak"]
    relasi = []
    for j in range(len(katalog)):
        i = int(induk[j])
        if i < 0:
            continue
        # Penjaga: metode ruang-waktu tidak dipakai untuk mengaitkan gempa yang sangat jauh.
        batas_km = max(bj["faktor_rupture"] * panjang_rupture_km(m[i]), bj["min_km"])
        terklaster = bool(le[j] < eta0 and r[j] <= batas_km)
        relasi.append({
            "induk": i, "anak": j,
            "log_eta": float(le[j]), "log_T": float(lT[j]), "log_R": float(lR[j]),
            "jarak_km": float(r[j]), "selang_hari": float(dt[j] * 365.25),
            "skor": float(skor[j]) if terklaster else 0.0,
            "terklaster": terklaster,
            "di_luar_batas_jarak": bool(r[j] > batas_km),
        })
    return {"log_eta0": eta0, "model_campuran": model, "relasi": relasi}
