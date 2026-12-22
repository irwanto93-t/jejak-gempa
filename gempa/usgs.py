"""Mengambil katalog USGS (FDSN event web service, format GeoJSON)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from .util import ambil_url, iso

URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
BATAS_PER_PERMINTAAN = 20000


def url_query(mulai: datetime, selesai: datetime, kotak: dict, mag_min: float) -> str:
    q = {
        "format": "geojson",
        "eventtype": "earthquake",
        "starttime": mulai.strftime("%Y-%m-%dT%H:%M:%S"),
        "endtime": selesai.strftime("%Y-%m-%dT%H:%M:%S"),
        "minlatitude": kotak["lat"][0], "maxlatitude": kotak["lat"][1],
        "minlongitude": kotak["lon"][0], "maxlongitude": kotak["lon"][1],
        "minmagnitude": mag_min,
        "orderby": "time-asc",
        "limit": BATAS_PER_PERMINTAAN,
    }
    return f"{URL}?{urlencode(q)}"


def parse(isi: bytes) -> list[dict]:
    data = json.loads(isi)
    hasil = []
    for f in data.get("features", []):
        p, g = f["properties"], f["geometry"]["coordinates"]
        if p.get("type", "earthquake") != "earthquake" or p.get("mag") is None:
            continue
        t = p["time"] / 1000
        hasil.append({
            "id": f"usgs:{f['id']}",
            "t": t,
            "waktu": iso(t),
            "lat": round(g[1], 4),
            "lon": round(g[0], 4),
            "kedalaman": None if g[2] is None else round(g[2], 1),
            "mag": round(p["mag"], 2),
            "tipe_mag": p.get("magType"),
            "tempat": p.get("place"),
            "status": p.get("status"),
            "diperbarui": p.get("updated"),
        })
    return hasil


def ambil_rentang(mulai: datetime, selesai: datetime, kotak: dict, mag_min: float) -> list[dict]:
    """Ambil per potongan waktu; potongan yang penuh dibelah dua supaya tidak ada yang terpotong."""
    hasil = parse(ambil_url(url_query(mulai, selesai, kotak, mag_min), timeout=120))
    if len(hasil) >= BATAS_PER_PERMINTAAN and selesai - mulai > timedelta(hours=1):
        tengah = mulai + (selesai - mulai) / 2
        return ambil_rentang(mulai, tengah, kotak, mag_min) + ambil_rentang(tengah, selesai, kotak, mag_min)
    return hasil


def potongan_tahunan(mulai: datetime, selesai: datetime):
    a = mulai
    while a < selesai:
        b = min(datetime(a.year + 1, 1, 1, tzinfo=timezone.utc), selesai)
        yield a, b
        a = b


# ---------------------------------------------------------------- mekanisme fokus

def url_detail(id_usgs: str) -> str:
    return f"{URL}?{urlencode({'eventid': id_usgs, 'format': 'geojson'})}"


def _f(p: dict, k: str):
    try:
        return float(p[k])
    except (KeyError, TypeError, ValueError):
        return None


def parse_mekanisme(isi: bytes) -> dict | None:
    """Ambil bidang nodal dari produk moment-tensor (utama) atau focal-mechanism (cadangan)."""
    prop = json.loads(isi).get("properties", {})
    produk = prop.get("products", {})
    for jenis in ("moment-tensor", "focal-mechanism"):
        for p in produk.get(jenis, []):
            q = p.get("properties", {})
            b1 = [_f(q, f"nodal-plane-1-{k}") for k in ("strike", "dip", "rake")]
            b2 = [_f(q, f"nodal-plane-2-{k}") for k in ("strike", "dip", "rake")]
            if None in b1 or None in b2:
                continue
            return {
                "bidang1": b1, "bidang2": b2,
                "sumber": f"{jenis}:{p.get('source')}",
                "m0": _f(q, "scalar-moment"),
                "kedalaman_centroid": _f(q, "derived-depth"),
            }
    return None
