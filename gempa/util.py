"""Fungsi bantu umum: waktu, JSON, unduhan, jarak."""
from __future__ import annotations

import json
import math
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

R_BUMI_KM = 6371.0
DETIK_PER_TAHUN = 365.25 * 86400
AGEN = "jejak-gempa/0.1 (+https://github.com)"


def sekarang() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(t: float) -> str:
    """Epoch detik -> ISO 8601 UTC."""
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def ke_epoch(teks: str) -> float:
    return datetime.fromisoformat(teks.replace("Z", "+00:00")).timestamp()


def muat_json(path: Path, bawaan):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return bawaan


def tulis_json(path: Path, isi, rapat: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if rapat:
        teks = json.dumps(isi, ensure_ascii=False, separators=(",", ":"))
    else:
        teks = json.dumps(isi, ensure_ascii=False, indent=1)
    path.write_text(teks + "\n", encoding="utf-8")


def ambil_url(url: str, timeout: float = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": AGEN})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def di_kotak(lat: float, lon: float, kotak: dict) -> bool:
    return kotak["lat"][0] <= lat <= kotak["lat"][1] and kotak["lon"][0] <= lon <= kotak["lon"][1]


def jarak_km(lat1, lon1, lat2, lon2):
    """Jarak episentral (haversine). Menerima skalar atau array numpy."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp = p2 - p1
    dl = np.radians(lon2) - np.radians(lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * R_BUMI_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def panjang_rupture_km(m: float) -> float:
    """Panjang rupture bawah permukaan, Wells & Coppersmith (1994), semua jenis sesar."""
    return 10 ** (-2.44 + 0.59 * m)


def bulat(x: float, n: int = 3) -> float:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), n)
