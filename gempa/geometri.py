"""Geometri tektonik: zona subduksi Slab2 dan jejak sesar aktif.

Slab2 (Hayes dkk. 2018) didistribusikan USGS lewat ScienceBase dalam bentuk grid netCDF4
(<zona>_slab2_dep_<tgl>.grd, kedalaman dalam km, bernilai negatif) dan poligon batas
(<zona>_slab2_clp_<tgl>.csv, pasangan lon,lat). Berkas itu diubah ke format ringkas:
    data/geometri/slab2/<zona>.npz   (x, y, kedalaman positif km, float32)
    data/geometri/slab2/<zona>.json  (poligon batas)

Sesar diambil dari GEM Global Active Faults (Styron & Pagani 2020), dipotong ke wilayah konteks.
Sumber sesar lain (mis. PuSGeN 2017) dapat ditambahkan sebagai GeoJSON LineString di
data/geometri/sesar_<nama>.geojson dengan properti: id, nama, jenis.
"""
from __future__ import annotations

import io
import json
import re
import tarfile
import zipfile
from pathlib import Path

import numpy as np

from .util import ambil_url, tulis_json

GEM_URL = ("https://raw.githubusercontent.com/GEMScienceTools/gem-global-active-faults/"
           "master/geojson/gem_active_faults_harmonized.geojson")


# ---------------------------------------------------------------- Slab2

def ubah_slab2(grd: bytes | Path, clp: str, tujuan: Path, zona: str, langkah: float | None = 0.1) -> Path:
    """Ubah grid netCDF4 + CSV poligon Slab2 menjadi npz + json ringkas."""
    import h5py

    sumber = io.BytesIO(grd) if isinstance(grd, (bytes, bytearray)) else grd
    with h5py.File(sumber, "r") as f:
        x = np.asarray(f["x"][:], float)
        y = np.asarray(f["y"][:], float)
        z = np.asarray(f["z"][:], float)
    z = np.where(np.isfinite(z), -z, np.nan)  # Slab2: kedalaman negatif -> positif
    x = np.mod(x, 360)
    if y[0] > y[-1]:
        y, z = y[::-1], z[::-1]
    if langkah and len(x) > 1 and abs(x[1] - x[0]) < langkah - 1e-9:
        k = max(1, int(round(langkah / abs(x[1] - x[0]))))
        x, y, z = x[::k], y[::k], z[::k, ::k]
    poligon = [[float(a) % 360, float(b)] for a, b in
               (baris.split(",")[:2] for baris in clp.strip().splitlines() if "," in baris)]
    tujuan.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(tujuan / f"{zona}.npz", x=x.astype(np.float32), y=y.astype(np.float32),
                        z=z.astype(np.float32))
    tulis_json(tujuan / f"{zona}.json", {"zona": zona, "batas": poligon}, rapat=True)
    return tujuan / f"{zona}.npz"


def _daftar_sciencebase(item: str) -> list[dict]:
    """Daftar berkas pada item ScienceBase beserta anak-anaknya."""
    berkas = []
    data = json.loads(ambil_url(f"https://www.sciencebase.gov/catalog/item/{item}?format=json", 60))
    berkas += data.get("files", [])
    try:
        anak = json.loads(ambil_url(
            f"https://www.sciencebase.gov/catalog/items?parentId={item}&format=json&max=200&fields=files", 60))
        for a in anak.get("items", []):
            berkas += a.get("files", [])
    except Exception:
        pass
    return berkas


def ambil_slab2(konfig: dict, tujuan: Path, mentah: Path | None = None) -> dict:
    """Unduh dan ubah grid Slab2 untuk zona di konfig.

    Urutan sumber: (1) berkas mentah lokal di `mentah/` (letakkan manual bila unduhan gagal),
    (2) berkas tunggal di item ScienceBase, (3) arsip zip/tar.gz di item itu.
    """
    zona = konfig["zona"]
    pola = {z: (re.compile(rf"(^|/){z}_slab2_dep_[^/]*\.grd$"), re.compile(rf"(^|/){z}_slab2_clp_[^/]*\.csv$"))
            for z in zona}
    ditemukan: dict[str, dict] = {z: {} for z in zona}

    def catat(nama: str, ambil):
        for z, (p_dep, p_clp) in pola.items():
            if p_dep.search(nama) and "dep" not in ditemukan[z]:
                ditemukan[z]["dep"] = ambil()
            elif p_clp.search(nama) and "clp" not in ditemukan[z]:
                ditemukan[z]["clp"] = ambil().decode("utf-8", "replace")

    if mentah and mentah.exists():
        for p in mentah.rglob("*"):
            if p.is_file():
                catat(p.name, p.read_bytes)

    galat = []
    if any(len(v) < 2 for v in ditemukan.values()):
        try:
            berkas = _daftar_sciencebase(konfig["sciencebase_item"])
            for b in berkas:
                if b.get("url"):
                    catat(b.get("name", ""), lambda u=b["url"]: ambil_url(u, 300))
            if any(len(v) < 2 for v in ditemukan.values()):
                for b in berkas:
                    nama = b.get("name", "")
                    if b.get("url") and nama.lower().endswith((".zip", ".tar.gz", ".tgz")):
                        isi = ambil_url(b["url"], 1800)
                        if nama.lower().endswith(".zip"):
                            with zipfile.ZipFile(io.BytesIO(isi)) as zf:
                                for n in zf.namelist():
                                    catat(n, lambda n=n: zf.read(n))
                        else:
                            with tarfile.open(fileobj=io.BytesIO(isi), mode="r:gz") as tf:
                                for m in tf.getmembers():
                                    if m.isfile():
                                        catat(m.name, lambda m=m: tf.extractfile(m).read())
        except Exception as e:
            galat.append(f"ScienceBase: {type(e).__name__}: {e}"[:300])

    hasil = {"diubah": [], "tidak_ada": [], "galat": galat}
    for z, v in ditemukan.items():
        if "dep" in v and "clp" in v:
            ubah_slab2(v["dep"], v["clp"], tujuan, z, konfig.get("langkah_derajat", 0.1))
            hasil["diubah"].append(z)
        else:
            hasil["tidak_ada"].append(z)
    return hasil


class Slab:
    def __init__(self, zona: str, x, y, z, batas):
        from scipy.interpolate import RegularGridInterpolator

        self.zona = zona
        self.batas = np.asarray(batas, float)
        self._interp = RegularGridInterpolator((np.asarray(y, float), np.asarray(x, float)), np.asarray(z, float),
                                               bounds_error=False, fill_value=np.nan)

    def kedalaman(self, lat, lon):
        """Kedalaman permukaan slab (km) di titik; NaN jika di luar poligon atau grid."""
        lon = np.mod(np.asarray(lon, float), 360)
        lat = np.asarray(lat, float)
        d = self._interp(np.column_stack([lat, lon]))
        return np.where(di_poligon(lon, lat, self.batas), d, np.nan)


def muat_slab(folder: Path) -> list[Slab]:
    hasil = []
    for p in sorted(folder.glob("*.npz")):
        g = np.load(p)
        batas = json.loads(p.with_suffix(".json").read_text(encoding="utf-8"))["batas"]
        hasil.append(Slab(p.stem, g["x"], g["y"], g["z"], batas))
    return hasil


def di_poligon(x, y, poligon) -> np.ndarray:
    """Uji titik di dalam poligon (ray casting), vektor."""
    x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))
    px, py = poligon[:, 0], poligon[:, 1]
    dalam = np.zeros(x.shape, bool)
    j = len(px) - 1
    for i in range(len(px)):
        silang = ((py[i] > y) != (py[j] > y)) & (
            x < (px[j] - px[i]) * (y - py[i]) / ((py[j] - py[i]) + 1e-300) + px[i])
        dalam ^= silang
        j = i
    return dalam


# ---------------------------------------------------------------- sesar

def _di_kotak_garis(koord, kotak) -> bool:
    return any(kotak["lon"][0] <= p[0] <= kotak["lon"][1] and kotak["lat"][0] <= p[1] <= kotak["lat"][1]
               for p in koord)


def ambil_sesar_gem(kotak: dict, tujuan: Path) -> int:
    data = json.loads(ambil_url(GEM_URL, 300))
    return tulis_sesar_gem(data, kotak, tujuan)


def tulis_sesar_gem(data: dict, kotak: dict, tujuan: Path) -> int:
    fitur = []
    for f in data.get("features", []):
        g = f.get("geometry") or {}
        garis = [g["coordinates"]] if g.get("type") == "LineString" else g.get("coordinates", []) \
            if g.get("type") == "MultiLineString" else []
        p = f.get("properties", {})
        for k, koord in enumerate(garis):
            if not _di_kotak_garis(koord, kotak):
                continue
            fitur.append({
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[round(a, 4), round(b, 4)] for a, b, *_ in koord]},
                "properties": {
                    "id": f"gem:{p.get('catalog_id')}" + (f"-{k}" if len(garis) > 1 else ""),
                    "nama": p.get("name"),
                    "jenis": p.get("slip_type"),
                    "katalog": p.get("catalog_name"),
                    "laju_geser": p.get("net_slip_rate"),
                },
            })
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    tujuan.write_text(json.dumps({"type": "FeatureCollection", "features": fitur}, ensure_ascii=False,
                                 separators=(",", ":")) + "\n", encoding="utf-8")
    return len(fitur)


class Sesar:
    """Kumpulan segmen garis sesar untuk pencarian sesar terdekat."""

    def __init__(self, fitur: list[dict], kecualikan_jenis=()):
        seg, milik = [], []
        self.fitur: list[dict] = []
        for f in fitur:
            p = f["properties"]
            if p.get("jenis") in kecualikan_jenis:
                continue
            k = np.asarray(f["geometry"]["coordinates"], float)[:, :2]
            for a, b in zip(k[:-1], k[1:]):
                seg.append((a[0], a[1], b[0], b[1]))
                milik.append(len(self.fitur))
            self.fitur.append(p)
        self.seg = np.asarray(seg, float).reshape(-1, 4)
        self.milik = np.asarray(milik, int)

    def terdekat(self, lat: float, lon: float, maks_km: float):
        """Kembalikan (properti sesar, jarak km) terdekat dalam maks_km, atau (None, None)."""
        if not len(self.seg):
            return None, None
        dd = maks_km / 111.0 + 0.05
        s = self.seg
        pilih = ((np.minimum(s[:, 1], s[:, 3]) - dd <= lat) & (np.maximum(s[:, 1], s[:, 3]) + dd >= lat)
                 & (np.minimum(s[:, 0], s[:, 2]) - dd * 2 <= lon) & (np.maximum(s[:, 0], s[:, 2]) + dd * 2 >= lon))
        if not pilih.any():
            return None, None
        s = s[pilih]
        kx = 111.195 * np.cos(np.radians(lat))  # proyeksi ekuirektangular lokal
        ax, ay = (s[:, 0] - lon) * kx, (s[:, 1] - lat) * 111.195
        bx, by = (s[:, 2] - lon) * kx, (s[:, 3] - lat) * 111.195
        dx, dy = bx - ax, by - ay
        t = np.clip(-(ax * dx + ay * dy) / (dx * dx + dy * dy + 1e-12), 0, 1)
        d = np.hypot(ax + t * dx, ay + t * dy)
        i = int(np.argmin(d))
        if d[i] > maks_km:
            return None, None
        return self.fitur[self.milik[np.nonzero(pilih)[0][i]]], float(d[i])


def muat_sesar(folder: Path, kecualikan_jenis=()) -> Sesar:
    fitur = []
    for p in sorted(folder.glob("sesar_*.geojson")):
        fitur += json.loads(p.read_text(encoding="utf-8"))["features"]
    return Sesar(fitur, kecualikan_jenis)
