"""Mengambil data gempa BMKG (data.bmkg.go.id).

API publik BMKG hanya memuat daftar terbaru (gempa terakhir, 15 gempa M5+, 15 gempa dirasakan).
Arsip dibangun sendiri dengan mengambil berkala; gempa yang sudah tersimpan tidak hilang.
"""
from __future__ import annotations

import json
import re

from .util import iso, ke_epoch


def _angka(teks) -> float | None:
    if teks is None:
        return None
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(teks))
    return float(m.group().replace(",", ".")) if m else None


def _satu(g: dict) -> dict | None:
    try:
        t = ke_epoch(g["DateTime"])
        lat, lon = (float(x) for x in g["Coordinates"].split(","))
    except (KeyError, ValueError):
        return None
    mag = _angka(g.get("Magnitude"))
    if mag is None:
        return None
    return {
        # BMKG tidak memberi ID; bentuk dari waktu + koordinat.
        "id": f"bmkg:{int(t)}:{lat:.2f}:{lon:.2f}",
        "t": t,
        "waktu": iso(t),
        "lat": round(lat, 4),
        "lon": round(lon, 4),
        "kedalaman": _angka(g.get("Kedalaman")),
        "mag": round(mag, 2),
        "tipe_mag": "M (BMKG)",
        "tempat": g.get("Wilayah"),
        "dirasakan": g.get("Dirasakan"),
        "potensi": g.get("Potensi"),
    }


def parse(isi: bytes) -> list[dict]:
    data = json.loads(isi)
    gempa = data.get("Infogempa", {}).get("gempa", [])
    if isinstance(gempa, dict):  # autogempa.json berisi satu objek
        gempa = [gempa]
    return [e for e in (_satu(g) for g in gempa) if e]
