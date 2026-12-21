"""Arsip katalog per sumber per tahun, dan penggabungan BMKG + USGS."""
from __future__ import annotations

import bisect
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .util import jarak_km, muat_json, tulis_json


def _tahun(e: dict) -> int:
    return datetime.fromtimestamp(e["t"], timezone.utc).year


def simpan(data: Path, sumber: str, gempa: list[dict]) -> int:
    """Simpan ke data/<sumber>/<tahun>.json. Gempa yang sudah ada diganti versi terbaru. Kembalikan jumlah baru."""
    per_tahun = defaultdict(list)
    for e in gempa:
        per_tahun[_tahun(e)].append(e)
    baru = 0
    for th, daftar in per_tahun.items():
        path = data / sumber / f"{th}.json"
        arsip = {e["id"]: e for e in muat_json(path, [])}
        for e in daftar:
            baru += e["id"] not in arsip
            arsip[e["id"]] = e
        tulis_json(path, sorted(arsip.values(), key=lambda e: e["t"]), rapat=True)
    return baru


def muat(data: Path, sumber: str) -> list[dict]:
    hasil = []
    for path in sorted((data / sumber).glob("*.json")):
        hasil.extend(muat_json(path, []))
    return sorted(hasil, key=lambda e: e["t"])


def terakhir(data: Path, sumber: str) -> float | None:
    berkas = sorted((data / sumber).glob("*.json"))
    if not berkas:
        return None
    isi = muat_json(berkas[-1], [])
    return isi[-1]["t"] if isi else None


def gabung(usgs: list[dict], bmkg: list[dict], detik: float, km: float) -> list[dict]:
    """Gabungkan dua katalog. Gempa yang sama (selisih <= detik dan <= km) jadi satu entri.

    Lokasi dan magnitudo utama diambil dari USGS supaya analisis konsisten di seluruh wilayah;
    nilai BMKG tetap disimpan di kolom `bmkg` dan selisihnya dicatat.
    """
    usgs = sorted(usgs, key=lambda e: e["t"])
    waktu = [e["t"] for e in usgs]
    dipakai: set[int] = set()
    hasil = [dict(e, sumber=["usgs"]) for e in usgs]
    sisa = []
    for b in bmkg:
        i0 = bisect.bisect_left(waktu, b["t"] - detik)
        i1 = bisect.bisect_right(waktu, b["t"] + detik)
        calon = []
        for i in range(i0, i1):
            if i in dipakai:
                continue
            d = float(jarak_km(b["lat"], b["lon"], usgs[i]["lat"], usgs[i]["lon"]))
            if d <= km:
                calon.append((abs(usgs[i]["t"] - b["t"]) / detik + d / km, i, d))
        if not calon:
            sisa.append(dict(b, sumber=["bmkg"]))
            continue
        _, i, d = min(calon)
        dipakai.add(i)
        e = hasil[i]
        e["sumber"] = ["usgs", "bmkg"]
        e["bmkg"] = {
            "id": b["id"], "waktu": b["waktu"], "lat": b["lat"], "lon": b["lon"],
            "kedalaman": b["kedalaman"], "mag": b["mag"], "tempat": b["tempat"],
        }
        e["selisih"] = {
            "detik": round(b["t"] - e["t"], 1),
            "km": round(d, 1),
            "mag": round(b["mag"] - e["mag"], 2),
        }
    return sorted(hasil + sisa, key=lambda e: e["t"])
