"""Alur kerja: ambil data, gabungkan, analisis, tulis hasil."""
from __future__ import annotations

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import bmkg, geometri, katalog, usgs
from .analisis import coulomb, etas, gardner_knopoff, struktur, zaliapin
from .util import ambil_url, bulat, di_kotak, iso, muat_json, sekarang, tulis_json


def _konfig(config: Path) -> tuple[dict, dict]:
    return muat_json(config / "wilayah.json", {}), muat_json(config / "analisis.json", {})


# ---------------------------------------------------------------- pengambilan

def ambil(config: Path, data: Path, waktu: datetime | None = None) -> dict:
    """Pembaruan rutin: USGS sejak data terakhir (dengan tumpang tindih untuk revisi), plus BMKG terkini."""
    wil, _ = _konfig(config)
    waktu = waktu or sekarang()
    hasil = {"usgs_baru": 0, "bmkg_baru": 0, "galat": []}

    akhir = katalog.terakhir(data, "usgs")
    mulai = (datetime.fromtimestamp(akhir, timezone.utc) if akhir else waktu - timedelta(days=365))
    mulai -= timedelta(days=wil["usgs"]["hari_tumpang"])
    try:
        g = usgs.ambil_rentang(mulai, waktu, wil["konteks"], wil["usgs"]["mag_min"])
        hasil["usgs_baru"] = katalog.simpan(data, "usgs", g)
    except Exception as e:
        hasil["galat"].append(f"usgs: {type(e).__name__}: {e}"[:300])

    def satu(url):
        try:
            return bmkg.parse(ambil_url(url, 30)), None
        except Exception as e:
            return [], f"bmkg {url}: {type(e).__name__}: {e}"[:300]

    with ThreadPoolExecutor(max_workers=3) as ex:
        semua = []
        for g, galat in ex.map(satu, wil["bmkg"]["url"]):
            semua.extend(g)
            if galat:
                hasil["galat"].append(galat)
    hasil["bmkg_baru"] = katalog.simpan(data, "bmkg", semua)
    tulis_json(data / "status.json", {"diperbarui": iso(waktu.timestamp()), **hasil})
    return hasil


def ambil_historis(config: Path, data: Path, mulai: str | None = None, selesai: str | None = None) -> dict:
    """Isi arsip USGS dari tahun awal. Dijalankan sekali (atau untuk mengulang rentang tertentu)."""
    wil, _ = _konfig(config)
    a = datetime.fromisoformat(mulai or wil["usgs"]["mulai_historis"]).replace(tzinfo=timezone.utc)
    b = datetime.fromisoformat(selesai).replace(tzinfo=timezone.utc) if selesai else sekarang()
    total = 0
    for x, y in usgs.potongan_tahunan(a, b):
        g = usgs.ambil_rentang(x, y, wil["konteks"], wil["usgs"]["mag_min"])
        total += katalog.simpan(data, "usgs", g)
        print(f"  {x:%Y}: {len(g)} gempa", flush=True)
    return {"baru": total}


def ambil_mekanisme(config: Path, data: Path, batas: int | None = None) -> dict:
    """Ambil mekanisme fokus USGS untuk gempa M >= mag_min_mekanisme yang belum punya catatan."""
    wil, par = _konfig(config)
    m_min = par["coulomb"]["mag_min_mekanisme"]
    path = data / "mekanisme" / "usgs.json"
    arsip = muat_json(path, {})
    calon = [e for e in katalog.muat(data, "usgs") if e["mag"] >= m_min and e["id"] not in arsip
             and di_kotak(e["lat"], e["lon"], wil["konteks"])]
    calon.sort(key=lambda e: -e["t"])  # terbaru dulu
    if batas:
        calon = calon[:batas]
    galat, contoh = 0, []

    def satu(e):
        import time
        import urllib.error
        url = usgs.url_detail(e["id"].split(":", 1)[1])
        for coba in range(5):
            try:
                return e["id"], usgs.parse_mekanisme(ambil_url(url, 60)), None
            except urllib.error.HTTPError as x:
                if x.code in (404, 409):  # gempa dihapus/digabung di ComCat: catat sebagai tanpa mekanisme
                    return e["id"], None, None
                pesan = f"HTTP {x.code}"
                if x.code not in (429, 500, 502, 503, 504):
                    break
            except Exception as x:
                pesan = f"{type(x).__name__}: {x}"[:200]
            time.sleep(2 ** coba)
        return e["id"], None, pesan

    with ThreadPoolExecutor(max_workers=2) as ex:
        for k, (i, mek, g) in enumerate(ex.map(satu, calon)):
            if g:
                galat += 1
                if len(contoh) < 5:
                    contoh.append(f"{i}: {g}")
                continue
            arsip[i] = mek  # None = sudah dicek, tidak ada mekanisme
            if k % 200 == 199:
                tulis_json(path, arsip, rapat=True)
    tulis_json(path, arsip, rapat=True)
    return {"dicek": len(calon) - galat, "ada": sum(1 for v in arsip.values() if v), "galat": galat,
            "contoh_galat": contoh}


def ambil_geometri(config: Path, data: Path) -> dict:
    """Unduh Slab2 (ScienceBase) dan sesar GEM, ubah ke format ringkas di data/geometri/."""
    wil, _ = _konfig(config)
    folder = data / "geometri"
    hasil = geometri.ambil_slab2(wil["slab2"], folder / "slab2", mentah=folder / "slab2_mentah")
    try:
        hasil["sesar_gem"] = geometri.ambil_sesar_gem(wil["konteks"], folder / "sesar_gem.geojson")
    except Exception as e:
        hasil["galat"].append(f"GEM: {type(e).__name__}: {e}"[:300])
    return hasil


# ---------------------------------------------------------------- analisis

def _wilayah(e: dict, wil: dict) -> str:
    return "utama" if di_kotak(e["lat"], e["lon"], wil["utama"]) else "konteks"


def _katalog_analisis(data: Path, wil: dict, par: dict) -> list[dict]:
    g = wil["gabung"]
    semua = katalog.gabung(katalog.muat(data, "usgs"), katalog.muat(data, "bmkg"), g["detik"], g["km"])
    kat = [e for e in semua
           if e["mag"] is not None and e["mag"] >= par["mag_lengkap"] and di_kotak(e["lat"], e["lon"], wil["konteks"])]
    for e in kat:
        e["wilayah"] = _wilayah(e, wil)
    return kat


def _zaliapin(kat, par):
    if len(kat) > 1:
        return zaliapin.jalankan(kat, par["zaliapin"])
    return {"log_eta0": None, "model_campuran": None, "relasi": []}


def _latar(kat, zl):
    latar = [True] * len(kat)
    for r in zl["relasi"]:
        if r["terklaster"]:
            latar[r["anak"]] = False
    return latar


def latih_etas(config: Path, data: Path) -> dict:
    """Estimasi parameter ETAS (mingguan) dan simpan ke data/etas.json."""
    wil, par = _konfig(config)
    kat = _katalog_analisis(data, wil, par)
    zl = _zaliapin(kat, par)
    model = etas.latih(kat, _latar(kat, zl), {**par["etas"], "mag_lengkap": par["mag_lengkap"]})
    model["dilatih"] = iso(sekarang().timestamp())
    tulis_json(data / "etas.json", model)
    return model


def analisis(config: Path, data: Path) -> dict:
    wil, par = _konfig(config)
    kat = _katalog_analisis(data, wil, par)
    zl = _zaliapin(kat, par)
    gk = gardner_knopoff.jalankan(kat) if kat else {"relasi": []}

    # Fase 2: kelas tektonik dan struktur yang sama (jika data geometri tersedia).
    folder_geo = data / "geometri"
    ps = par["struktur"]
    slab = geometri.muat_slab(folder_geo / "slab2")
    sesar = geometri.muat_sesar(folder_geo, ps["kecualikan_jenis_sesar"])
    info = struktur.klasifikasi(kat, slab, sesar, ps) if kat else []
    rs = struktur.relasi_struktur(kat, info, ps) if kat else []

    # Fase 3: perubahan tegangan Coulomb dari sumber M>=6 yang punya mekanisme fokus.
    mekanisme = {k: v for k, v in muat_json(data / "mekanisme" / "usgs.json", {}).items() if v}
    rc = coulomb.jalankan(kat, info, mekanisme, par["coulomb"]) if kat and mekanisme else []

    # Fase 4: peluang dipicu menurut ETAS (parameter dari pelatihan mingguan).
    model_etas = muat_json(data / "etas.json", None)
    pe = {"p_dipicu": {}, "pasangan": []}
    if model_etas and model_etas.get("andal") and kat:
        anak = [j for j, e in enumerate(kat) if e["wilayah"] == "utama"]
        pe = etas.peluang(kat, _latar(kat, zl), model_etas, anak)

    # Pohon klaster dari tautan Zaliapin yang terklaster.
    induk_zl = {r["anak"]: r for r in zl["relasi"]}
    akar = list(range(len(kat)))
    for j in range(len(kat)):  # urut waktu: induk selalu diproses lebih dulu
        r = induk_zl.get(j)
        if r and r["terklaster"]:
            akar[j] = akar[r["induk"]]
    anggota: dict[int, list[int]] = {}
    for j, a in enumerate(akar):
        anggota.setdefault(a, []).append(j)

    klaster = []
    id_klaster = {}
    for a, daftar in anggota.items():
        if len(daftar) < 2:
            continue
        if not any(kat[j]["wilayah"] == "utama" for j in daftar):
            continue
        terbesar = max(daftar, key=lambda j: (kat[j]["mag"], -kat[j]["t"]))
        kid = f"K-{kat[terbesar]['waktu'][:10]}-{kat[terbesar]['id'].split(':')[-1][-6:]}"
        for j in daftar:
            id_klaster[j] = kid
        klaster.append({
            "id": kid,
            "gempa_terbesar": kat[terbesar]["id"],
            "mag_terbesar": kat[terbesar]["mag"],
            "akar": kat[a]["id"],
            "jumlah": len(daftar),
            "mulai": kat[daftar[0]]["waktu"],
            "selesai": kat[daftar[-1]]["waktu"],
            "pendahuluan": sum(1 for j in daftar if kat[j]["t"] < kat[terbesar]["t"]),
            "lintas_wilayah": len({kat[j]["wilayah"] for j in daftar}) > 1,
        })
    klaster.sort(key=lambda k: k["mulai"], reverse=True)

    def relevan(r):
        return kat[r["induk"]]["wilayah"] == "utama" or kat[r["anak"]]["wilayah"] == "utama"

    relasi = []
    for r in zl["relasi"]:
        if r["terklaster"] and relevan(r):
            relasi.append({
                "metode": "zaliapin", "induk": kat[r["induk"]]["id"], "anak": kat[r["anak"]]["id"],
                "jarak_km": bulat(r["jarak_km"], 1), "selang_hari": bulat(r["selang_hari"], 3),
                "skor": bulat(r["skor"], 3), "log_eta": bulat(r["log_eta"]),
                "log_T": bulat(r["log_T"]), "log_R": bulat(r["log_R"]),
            })
    for r in gk["relasi"]:
        if relevan(r):
            relasi.append({
                "metode": "gardner_knopoff", "induk": kat[r["induk"]]["id"], "anak": kat[r["anak"]]["id"],
                "jarak_km": bulat(r["jarak_km"], 1), "selang_hari": bulat(r["selang_hari"], 3),
                "jendela_km": bulat(r["jendela_km"], 1), "jendela_hari": bulat(r["jendela_hari"], 1),
            })

    for r in rs:
        if relevan(r):
            relasi.append({
                "metode": "struktur_sama", "induk": kat[r["induk"]]["id"], "anak": kat[r["anak"]]["id"],
                "jarak_km": bulat(r["jarak_km"], 1), "selang_hari": bulat(r["selang_hari"], 3),
                "struktur": r["struktur"], "batas_km": bulat(r["batas_km"], 1),
            })

    for r in rc:
        if relevan(r):
            relasi.append({
                "metode": "coulomb", "induk": kat[r["induk"]]["id"], "anak": kat[r["anak"]]["id"],
                "jarak_km": bulat(r["jarak_km"], 1), "selang_hari": bulat(r["selang_hari"], 3),
                "dcfs_bar": bulat(r["dcfs_bar"]), "dcfs_min_bar": bulat(r["dcfs_min_bar"]),
                "dcfs_maks_bar": bulat(r["dcfs_maks_bar"]), "kelas_coulomb": r["kelas_coulomb"],
                "mekanisme_penerima": r["mekanisme_penerima"],
            })

    for i, j, rho, dt, r in pe["pasangan"]:
        relasi.append({
            "metode": "etas", "induk": kat[i]["id"], "anak": kat[j]["id"],
            "jarak_km": bulat(r, 1), "selang_hari": bulat(dt, 3), "skor": bulat(rho, 3),
        })

    gk_induk = {r["anak"]: kat[r["induk"]]["id"] for r in gk["relasi"]}
    terlibat = {x for r in relasi for x in (r["induk"], r["anak"])}
    gempa = []
    for j, e in enumerate(kat):
        if e["wilayah"] != "utama" and e["id"] not in terlibat:
            continue
        r = induk_zl.get(j)
        gempa.append({
            "id": e["id"], "waktu": e["waktu"], "lat": e["lat"], "lon": e["lon"],
            "kedalaman": e["kedalaman"], "mag": e["mag"], "tipe_mag": e["tipe_mag"],
            "tempat": e["tempat"], "wilayah": e["wilayah"], "sumber": "+".join(e["sumber"]),
            "id_bmkg": e.get("bmkg", {}).get("id"), "mag_bmkg": e.get("bmkg", {}).get("mag"),
            "selisih_km": e.get("selisih", {}).get("km"),
            "induk_zaliapin": kat[r["induk"]]["id"] if r and r["terklaster"] else None,
            "skor_zaliapin": bulat(r["skor"], 3) if r and r["terklaster"] else None,
            "induk_gk": gk_induk.get(j),
            "klaster": id_klaster.get(j),
            "p_dipicu_etas": bulat(pe["p_dipicu"][j], 3) if j in pe["p_dipicu"] else None,
            **(info[j] if info else {}),
            "mekanisme": (lambda mk: None if not mk else "/".join(str(round(v)) for v in mk["bidang1"]))(
                mekanisme.get(e["id"])),
        })

    return {
        "meta": {
            "dibuat": iso(sekarang().timestamp()),
            "versi_metode": par["versi"],
            "parameter": par,
            "wilayah": wil["utama"], "wilayah_konteks": wil["konteks"], "gabung": wil["gabung"],
            "jumlah_gempa_dianalisis": len(kat),
            "mekanisme_fokus": len(mekanisme),
            "etas": None if not model_etas else {k: model_etas[k] for k in
                                                  ("parameter", "dilatih", "n_pelatihan", "konvergen",
                                                   "andal", "alasan_tidak_andal",
                                                   "rasio_cabang_perkiraan", "log_likelihood")},
            "geometri": {"slab2": [s.zona for s in slab], "segmen_sesar": len(sesar.fitur)},
            "log_eta0": bulat(zl["log_eta0"]),
            "model_campuran": zl["model_campuran"],
            "peringatan": ("Keterkaitan di sini adalah perkiraan statistik, bukan kepastian dan bukan prediksi "
                           "gempa. Informasi resmi gempa dan tsunami di Indonesia: BMKG."),
        },
        "gempa": gempa,
        "relasi": relasi,
        "klaster": klaster,
    }


# ---------------------------------------------------------------- keluaran

def tulis_hasil(hasil: dict, keluar: Path) -> list[Path]:
    keluar.mkdir(parents=True, exist_ok=True)
    berkas = []

    def csv_tulis(nama, baris):
        p = keluar / nama
        kolom = []
        for b in baris:
            kolom += [k for k in b if k not in kolom]
        with p.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=kolom)
            w.writeheader()
            w.writerows(baris)
        berkas.append(p)

    csv_tulis("gempa.csv", hasil["gempa"])
    csv_tulis("relasi.csv", hasil["relasi"])
    csv_tulis("klaster.csv", hasil["klaster"])

    posisi = {e["id"]: (e["lon"], e["lat"]) for e in hasil["gempa"]}
    fitur = [{
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [e["lon"], e["lat"]]},
        "properties": {k: v for k, v in e.items() if k not in ("lat", "lon")},
    } for e in hasil["gempa"]]
    fitur += [{
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": [posisi[r["induk"]], posisi[r["anak"]]]},
        "properties": r,
    } for r in hasil["relasi"] if r["induk"] in posisi and r["anak"] in posisi]
    p = keluar / "keterkaitan.geojson"
    p.write_text(json.dumps({"type": "FeatureCollection", "features": fitur}, ensure_ascii=False), encoding="utf-8")
    berkas.append(p)

    p = keluar / "meta.json"
    tulis_json(p, {**hasil["meta"], "jumlah_relasi": len(hasil["relasi"]), "jumlah_klaster": len(hasil["klaster"])})
    berkas.append(p)
    return berkas
