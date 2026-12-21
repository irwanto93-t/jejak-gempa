"""Deklasterisasi jendela Gardner & Knopoff (1974).

Jendela (rumus pendekatan van Stiphout, Zhuang & Marsan 2012, CORSSA):
    L(M) = 10^(0.1238 M + 0.983)  km
    T(M) = 10^(0.032 M + 2.7389)  hari, untuk M >= 6.5
           10^(0.5409 M - 0.547)  hari, untuk M <  6.5

Gempa diproses dari magnitudo terbesar. Gempa lebih kecil sesudahnya, di dalam jendela,
dan belum punya induk, ditandai sebagai susulan dari gempa itu.
"""
from __future__ import annotations

import bisect

import numpy as np

from ..util import jarak_km


def jendela(m: float) -> tuple[float, float]:
    L = 10 ** (0.1238 * m + 0.983)
    T = 10 ** (0.032 * m + 2.7389) if m >= 6.5 else 10 ** (0.5409 * m - 0.547)
    return L, T


def jalankan(katalog: list[dict]) -> dict:
    n = len(katalog)
    t = np.array([e["t"] for e in katalog], float)
    lat = np.array([e["lat"] for e in katalog], float)
    lon = np.array([e["lon"] for e in katalog], float)
    m = np.array([e["mag"] for e in katalog], float)
    waktu = t.tolist()
    induk = np.full(n, -1, dtype=np.int64)
    for i in sorted(range(n), key=lambda k: (-m[k], t[k])):
        if induk[i] >= 0:  # sudah jadi susulan gempa lebih besar
            continue
        L, T = jendela(m[i])
        a = bisect.bisect_right(waktu, t[i])
        b = bisect.bisect_right(waktu, t[i] + T * 86400)
        if a >= b:
            continue
        idx = np.arange(a, b)
        idx = idx[(induk[idx] < 0) & (m[idx] < m[i])]
        if not len(idx):
            continue
        d = jarak_km(lat[i], lon[i], lat[idx], lon[idx])
        induk[idx[d <= L]] = i
    relasi = []
    for j in np.nonzero(induk >= 0)[0]:
        i = int(induk[j])
        L, T = jendela(m[i])
        relasi.append({
            "induk": i, "anak": int(j),
            "jarak_km": float(jarak_km(lat[i], lon[i], lat[j], lon[j])),
            "selang_hari": float((t[j] - t[i]) / 86400),
            "jendela_km": L, "jendela_hari": T,
        })
    return {"relasi": relasi}
