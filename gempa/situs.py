"""Membangun situs statis: peta, daftar & halaman klaster (narasi untuk jurnalis), metodologi, unduhan."""
from __future__ import annotations

import json
import shutil
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from .util import muat_json

NAMA_ZONA = {
    "sum": "Sunda (Andaman–Sumatra–Jawa–Nusa Tenggara)", "phi": "Palung Filipina", "man": "Palung Manila",
    "sul": "Sulawesi Utara", "cot": "Palung Cotabato", "hal": "Halmahera", "png": "New Britain (Papua Nugini)",
    "sol": "Solomon", "ryu": "Ryukyu", "izu": "Izu–Bonin–Mariana",
}
JENIS_SESAR = {
    "Dextral": "geser menganan", "Sinistral": "geser mengiri", "Reverse": "naik", "Normal": "turun",
    "Dextral_Transform": "transform menganan", "Sinistral_Transform": "transform mengiri",
    "Normal_Dextral": "turun-menganan", "Normal_Sinistral": "turun-mengiri",
    "Reverse_Dextral": "naik-menganan", "Reverse_Sinistral": "naik-mengiri",
    "Dextral_Normal": "menganan-turun", "Sinistral_Normal": "mengiri-turun",
    "Dextral_Reverse": "menganan-naik", "Sinistral_Reverse": "mengiri-naik",
}
NAMA_METODE = {
    "zaliapin": "Zaliapin (ruang-waktu)", "gardner_knopoff": "Gardner–Knopoff (jendela)",
    "struktur_sama": "Struktur sama", "coulomb": "Tegangan Coulomb", "etas": "ETAS",
}
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
         "November", "Desember"]
PERINGATAN = ("<b>Bukan prediksi gempa.</b> Keterkaitan di sini adalah perkiraan statistik dan fisis dengan "
              "ketidakpastian. Informasi resmi gempa dan peringatan tsunami di Indonesia: "
              "<a href=\"https://www.bmkg.go.id\">BMKG</a>.")


def _dt(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def tanggal(iso: str, jam: bool = True) -> str:
    d = _dt(iso)
    w = d + timedelta(hours=7)
    teks = f"{d.day} {BULAN[d.month - 1]} {d.year}"
    if jam:
        teks += f", {d:%H:%M} UTC ({w:%H:%M} WIB" + (", hari berikutnya" if w.date() > d.date() else "") + ")"
    return teks


def angka(x, n=1) -> str:
    return f"{x:.{n}f}".replace(".", ",")


def mag(x) -> str:
    return "M" + angka(float(x), 1)


ARAH = {"NNE": "utara-timur laut", "ENE": "timur-timur laut", "ESE": "timur-tenggara", "SSE": "selatan-tenggara",
        "SSW": "selatan-barat daya", "WSW": "barat-barat daya", "WNW": "barat-barat laut", "NNW": "utara-barat laut",
        "NE": "timur laut", "SE": "tenggara", "SW": "barat daya", "NW": "barat laut",
        "N": "utara", "E": "timur", "S": "selatan", "W": "barat"}


def tempat(teks: str | None) -> str:
    """'102 km NE of Lospalos, Timor Leste' -> '102 km timur laut Lospalos, Timor Leste'."""
    import re
    if not teks:
        return "lokasi tanpa nama"
    m = re.match(r"^(\d+(?:\.\d+)?) km ([NSEW]{1,3}) of (.+)$", teks)
    if m:
        return f"{m.group(1)} km {ARAH.get(m.group(2), m.group(2))} {m.group(3)}"
    return teks.replace(" region", "").replace("Pusat gempa berada di ", "")


def kalimat_tektonik(e: dict) -> str:
    z = NAMA_ZONA.get(e.get("zona_slab") or "", e.get("zona_slab") or "")
    k = e.get("kelas")
    if k == "antarmuka":
        s = f"Gempa ini berada di bidang kontak antarlempeng (megathrust) zona subduksi {z}."
    elif k == "intraslab":
        s = f"Gempa ini terjadi di dalam lempeng yang menunjam (intraslab) di zona subduksi {z}."
    elif k == "lempeng_atas":
        s = f"Gempa ini terjadi di kerak lempeng atas, di atas zona subduksi {z}."
    elif k == "kerak":
        s = "Gempa ini adalah gempa dangkal di kerak bumi, di luar model zona subduksi."
    elif k == "dalam":
        s = "Gempa ini adalah gempa menengah–dalam di luar model zona subduksi."
    else:
        return ""
    if e.get("sesar_id"):
        nama = e.get("sesar_nama")
        jenis = JENIS_SESAR.get(e.get("sesar_jenis") or "", (e.get("sesar_jenis") or "").lower())
        s += (f" Episenternya sekitar {angka(e['sesar_jarak_km'])} km dari jejak sesar aktif "
              + (f"{nama} " if nama else "") + (f"(jenis {jenis})" if jenis else "") + ".")
    return s


class Situs:
    def __init__(self, hasil: dict, publik: Path, statis: Path, data: Path):
        self.h = hasil
        self.pub = publik
        self.statis = statis
        self.data = data
        self.gempa = {e["id"]: e for e in hasil["gempa"]}
        self.relasi_anak = defaultdict(list)
        self.relasi_induk = defaultdict(list)
        for r in hasil["relasi"]:
            self.relasi_anak[r["anak"]].append(r)
            self.relasi_induk[r["induk"]].append(r)
        self.anggota = defaultdict(list)
        for e in hasil["gempa"]:
            if e.get("klaster"):
                self.anggota[e["klaster"]].append(e)

    # ------------------------------------------------------------ kerangka
    def halaman(self, judul: str, isi: str, akar: str = "", kelas_body: str = "", kepala: str = "") -> str:
        menu = [("index.html", "Peta"), ("klaster/index.html", "Klaster"), ("metodologi.html", "Metodologi"),
                ("unduh.html", "Unduh data")]
        nav = "".join(f'<a href="{akar}{u}">{t}</a>' for u, t in menu)
        return f"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(judul)} · Jejak Gempa</title>
<link rel="stylesheet" href="{akar}static/gaya.css">
{kepala}
</head>
<body class="{kelas_body}">
<header class="atas"><a class="merek" href="{akar}index.html">Jejak Gempa</a><nav>{nav}</nav></header>
<div class="peringatan">{PERINGATAN}</div>
{isi}
<footer>Data: USGS ComCat, BMKG, Slab2 (USGS), GEM Global Active Faults. Diperbarui {tanggal(self.h['meta']['dibuat'])}.
Versi metode {escape(str(self.h['meta']['versi_metode']))}.</footer>
</body>
</html>
"""

    def tulis(self) -> int:
        self.pub.mkdir(parents=True, exist_ok=True)
        if (self.pub / "static").exists():
            shutil.rmtree(self.pub / "static")
        shutil.copytree(self.statis, self.pub / "static")
        n = 0
        n += self._data_peta()
        (self.pub / "index.html").write_text(self._peta(), encoding="utf-8"); n += 1
        (self.pub / "metodologi.html").write_text(self._metodologi(), encoding="utf-8"); n += 1
        (self.pub / "unduh.html").write_text(self._unduh(), encoding="utf-8"); n += 1
        n += self._klaster()
        return n

    # ------------------------------------------------------------ data peta
    def _data_peta(self) -> int:
        folder = self.pub / "data"
        folder.mkdir(parents=True, exist_ok=True)
        per_tahun = defaultdict(lambda: {"gempa": [], "relasi": []})
        for e in self.h["gempa"]:
            per_tahun[e["waktu"][:4]]["gempa"].append({
                "id": e["id"], "w": e["waktu"], "la": e["lat"], "lo": e["lon"], "kd": e["kedalaman"],
                "m": e["mag"], "tp": tempat(e["tempat"]), "kl": e.get("kelas"), "z": e.get("zona_slab"),
                "k": e.get("klaster"), "pe": e.get("p_dipicu_etas"), "s": e["sumber"], "wl": e["wilayah"],
            })
        for r in self.h["relasi"]:
            a, b = self.gempa.get(r["induk"]), self.gempa.get(r["anak"])
            if not a or not b:
                continue
            per_tahun[b["waktu"][:4]]["relasi"].append({
                "mt": r["metode"], "a": r["induk"], "b": r["anak"],
                "pa": [a["lat"], a["lon"]], "pb": [b["lat"], b["lon"]],
                "s": r.get("skor"), "dc": r.get("dcfs_bar"), "kc": r.get("kelas_coulomb"),
                "j": r.get("jarak_km"), "h": r.get("selang_hari"),
            })
        tahun = sorted(per_tahun)
        for th in tahun:
            (folder / f"peta-{th}.json").write_text(
                json.dumps(per_tahun[th], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        (folder / "indeks.json").write_text(json.dumps({"tahun": tahun}), encoding="utf-8")
        # Lapisan geometri
        sesar = muat_json(self.data / "geometri" / "sesar_gem.geojson", {"features": []})
        for p in sorted((self.data / "geometri").glob("sesar_*.geojson")):
            if p.name != "sesar_gem.geojson":
                sesar["features"] += muat_json(p, {"features": []})["features"]
        (folder / "sesar.json").write_text(json.dumps(
            [{"c": [[b, a] for a, b in f["geometry"]["coordinates"]], "j": f["properties"].get("jenis"),
              "n": f["properties"].get("nama")} for f in sesar["features"]], separators=(",", ":")), encoding="utf-8")
        slab = []
        for p in sorted((self.data / "geometri" / "slab2").glob("*.json")):
            s = muat_json(p, {})
            slab.append({"z": s["zona"], "n": NAMA_ZONA.get(s["zona"], s["zona"]),
                         "c": [[b, (a + 180) % 360 - 180] for a, b in s["batas"]]})
        (folder / "slab.json").write_text(json.dumps(slab, separators=(",", ":")), encoding="utf-8")
        return len(tahun) + 3

    def _peta(self) -> str:
        isi = """
<main class="peta-wadah">
  <aside class="panel">
    <h1>Peta keterkaitan gempa</h1>
    <p class="kecil">Titik = gempa M&ge;4,5. Garis = perkiraan keterkaitan antargempa. Klik titik untuk rinciannya.</p>
    <label>Tahun <select id="tahun"></select></label>
    <label>Magnitudo minimum <input id="mmin" type="range" min="4.5" max="8" step="0.5" value="4.5"> <output id="mmin-o">4,5</output></label>
    <fieldset><legend>Metode keterkaitan</legend>
      <label><input type="checkbox" data-mt="zaliapin" checked> <i class="garis zaliapin"></i>Zaliapin (ruang-waktu)</label>
      <label><input type="checkbox" data-mt="gardner_knopoff"> <i class="garis gardner_knopoff"></i>Gardner–Knopoff</label>
      <label><input type="checkbox" data-mt="struktur_sama" checked> <i class="garis struktur_sama"></i>Struktur sama</label>
      <label><input type="checkbox" data-mt="coulomb"> <i class="garis coulomb"></i>Coulomb (merah naik, biru turun)</label>
      <label><input type="checkbox" data-mt="etas"> <i class="garis etas"></i>ETAS</label>
    </fieldset>
    <fieldset><legend>Lapisan</legend>
      <label><input type="checkbox" id="l-sesar" checked> Sesar aktif (GEM)</label>
      <label><input type="checkbox" id="l-slab" checked> Batas zona subduksi (Slab2)</label>
    </fieldset>
    <fieldset><legend>Warna titik: kelas tektonik</legend>
      <div class="legenda" id="legenda"></div>
    </fieldset>
    <p class="kecil" id="ringkas"></p>
  </aside>
  <div id="peta"></div>
</main>
<script src="static/vendor/leaflet/leaflet.js"></script>
<script src="static/peta.js"></script>
"""
        kepala = '<link rel="stylesheet" href="static/vendor/leaflet/leaflet.css">'
        return self.halaman("Peta", isi, kelas_body="layar-penuh", kepala=kepala)

    # ------------------------------------------------------------ klaster
    def narasi(self, k: dict) -> str:
        anggota = sorted(self.anggota[k["id"]], key=lambda e: e["waktu"])
        utama = self.gempa[k["gempa_terbesar"]]
        p = []
        kd = f" pada kedalaman {angka(utama['kedalaman'], 0)} km" if utama.get("kedalaman") is not None else ""
        p.append(f"Pada {tanggal(utama['waktu'])} terjadi gempa {mag(utama['mag'])} di "
                 f"{escape(tempat(utama.get('tempat')))}{kd}. {kalimat_tektonik(utama)}")
        sesudah = [e for e in anggota if e["waktu"] > utama["waktu"]]
        sebelum = [e for e in anggota if e["waktu"] < utama["waktu"]]
        if sesudah:
            hari = (_dt(sesudah[-1]["waktu"]) - _dt(utama["waktu"])).total_seconds() / 86400
            skor = [e["skor_zaliapin"] for e in sesudah if e.get("skor_zaliapin") is not None]
            p.append(f"Dalam {angka(hari, 0)} hari sesudahnya tercatat {len(sesudah)} gempa M&ge;4,5 yang secara "
                     f"statistik kemungkinan besar merupakan gempa susulan dari gempa ini (metode Zaliapin"
                     + (f", skor rata-rata {angka(sum(skor) / len(skor), 2)} dari 1" if skor else "") + "). "
                     f"Yang terbesar di antaranya {mag(max(e['mag'] for e in sesudah))}.")
        durasi = (_dt(anggota[-1]["waktu"]) - _dt(anggota[0]["waktu"])).days / 365.25
        if durasi >= 2:
            p.append(f"Rangkaian ini panjang (sekitar {angka(durasi, 0)} tahun). Gempa-gempa yang jauh sesudahnya masih "
                     f"dapat ditelusuri ke gempa ini lewat rantai susulan-dari-susulan; makin jauh waktunya, makin lemah "
                     f"keterkaitannya. Peningkatan kegempaan setelah gempa sangat besar memang dapat berlangsung bertahun-tahun.")
        besar = [e for e in anggota if e["id"] != utama["id"] and e["mag"] >= max(7.0, utama["mag"] - 1.5)]
        if besar:
            p.append("Gempa besar lain dalam rangkaian ini: " + "; ".join(
                f"{mag(e['mag'])} {tanggal(e['waktu'], jam=False)} ({escape(tempat(e.get('tempat')))})"
                for e in sorted(besar, key=lambda e: -e["mag"])[:6]) + ".")
        if sebelum:
            p.append(f"Sebanyak {len(sebelum)} gempa terjadi lebih dulu dalam rangkaian yang sama dan kemungkinan "
                     f"merupakan gempa pendahuluan (foreshock). Status ini hanya bisa dinilai setelah gempa terbesar terjadi.")
        lintas = {e["wilayah"] for e in anggota}
        if len(lintas) > 1:
            p.append("Rangkaian ini melintasi batas wilayah Indonesia: sebagian gempanya berada di negara atau "
                     "perairan tetangga.")
        # Struktur sama: gempa besar sebelumnya
        st = [r for r in self.relasi_anak[utama["id"]] if r["metode"] == "struktur_sama"]
        if st:
            daftar = []
            for r in sorted(st, key=lambda r: r["selang_hari"])[:4]:
                a = self.gempa.get(r["induk"])
                if a:
                    daftar.append(f"{mag(a['mag'])} {tanggal(a['waktu'], jam=False)} ({angka(r['jarak_km'], 0)} km)")
            if daftar:
                p.append("Gempa ini berada di struktur sumber yang sama dengan gempa besar sebelumnya: "
                         + "; ".join(daftar) + ". Ini berarti berbagi sesar atau bidang subduksi, belum tentu saling memicu.")
        # Coulomb dari gempa terbesar
        co = [r for r in self.relasi_induk[utama["id"]] if r["metode"] == "coulomb"]
        if co:
            naik = [r for r in co if r["kelas_coulomb"] == "naik"]
            turun = [r for r in co if r["kelas_coulomb"] == "turun"]
            p.append(f"Perhitungan perubahan tegangan Coulomb menunjukkan gempa ini menaikkan tegangan "
                     f"(&ge;0,1 bar) di lokasi {len(naik)} gempa sesudahnya dan menurunkannya di {len(turun)} lokasi; "
                     f"{len(co) - len(naik) - len(turun)} lainnya tidak tegas karena bergantung pada bidang sesar yang dipilih.")
        co_masuk = [r for r in self.relasi_anak[utama["id"]] if r["metode"] == "coulomb" and r["kelas_coulomb"] == "naik"]
        if co_masuk:
            a = [self.gempa.get(r["induk"]) for r in co_masuk]
            a = [x for x in a if x]
            if a:
                b = max(a, key=lambda x: x["mag"])
                p.append(f"Sebaliknya, lokasi gempa ini sendiri berada di zona yang tegangannya dinaikkan oleh "
                         f"{len(a)} gempa sebelumnya, termasuk {mag(b['mag'])} pada {tanggal(b['waktu'], jam=False)}.")
        pe = [e["p_dipicu_etas"] for e in anggota if e.get("p_dipicu_etas") is not None]
        if pe:
            tinggi = sum(1 for x in pe if x >= 0.5)
            p.append(f"Menurut model ETAS, {tinggi} dari {len(pe)} gempa di wilayah Indonesia dalam rangkaian ini "
                     f"memiliki peluang dipicu oleh gempa lain lebih dari 50%.")
            if utama.get("p_dipicu_etas") is not None:
                p.append(f"Gempa terbesarnya sendiri memiliki peluang dipicu {angka(100 * utama['p_dipicu_etas'], 0)}%"
                         + (" sehingga kemungkinan merupakan gempa yang dipicu gempa sebelumnya."
                            if utama["p_dipicu_etas"] >= 0.5 else ", sehingga lebih mungkin merupakan gempa 'latar' yang tidak dipicu."))
        return "".join(f"<p>{x}</p>" for x in p)

    def _klaster(self) -> int:
        folder = self.pub / "klaster"
        folder.mkdir(parents=True, exist_ok=True)
        baris = []
        n = 0
        for k in self.h["klaster"]:
            utama = self.gempa.get(k["gempa_terbesar"])
            if not utama:
                continue
            baris.append(
                f'<tr data-m="{k["mag_terbesar"]}"><td><a href="{escape(k["id"])}.html">{tanggal(utama["waktu"], jam=False)}</a></td>'
                f'<td>{mag(k["mag_terbesar"])}</td><td>{escape(tempat(utama.get("tempat")))}</td>'
                f'<td>{k["jumlah"]}</td><td>{escape(utama.get("kelas") or "-").replace("_", " ")}</td>'
                f'<td>{"ya" if k["lintas_wilayah"] else ""}</td></tr>')
            (folder / f"{k['id']}.html").write_text(self._halaman_klaster(k, utama), encoding="utf-8")
            n += 1
        isi = f"""<main class="isi">
<h1>Klaster gempa</h1>
<p>Klaster adalah rangkaian gempa yang saling terkait menurut metode Zaliapin (gempa induk, susulan, dan pendahuluan).
Hanya klaster yang menyentuh wilayah Indonesia yang ditampilkan. Klik tanggal untuk membaca narasinya.</p>
<label>Magnitudo terbesar minimum <select id="saring"><option>4.5</option><option>5.5</option><option selected>6</option><option>7</option></select></label>
<table class="tabel" id="tabel"><thead><tr><th>Tanggal gempa terbesar</th><th>M</th><th>Lokasi</th><th>Jumlah gempa</th><th>Kelas tektonik</th><th>Lintas negara</th></tr></thead>
<tbody>{''.join(baris)}</tbody></table>
<script>
const s=document.getElementById('saring');function f(){{for(const r of document.querySelectorAll('#tabel tbody tr'))r.hidden=+r.dataset.m<+s.value}}s.onchange=f;f();
</script>
</main>"""
        (folder / "index.html").write_text(self.halaman("Klaster", isi, akar="../"), encoding="utf-8")
        return n + 1

    def _halaman_klaster(self, k: dict, utama: dict) -> str:
        anggota = sorted(self.anggota[k["id"]], key=lambda e: e["waktu"])
        catatan_tabel = ""
        if len(anggota) > 300:
            semua = len(anggota)
            anggota = [e for e in anggota if e["mag"] >= 5.5 or e["id"] == utama["id"]]
            catatan_tabel = (f'<p class="kecil">Klaster ini berisi {semua} gempa; tabel hanya menampilkan {len(anggota)} gempa '
                             f'M&ge;5,5. Daftar lengkap ada di <a href="../unduh/gempa.csv">gempa.csv</a> (kolom klaster = {escape(k["id"])}).</p>')

        def kls(e):
            return ' class="utama"' if e["id"] == utama["id"] else ""

        baris = "".join(
            f'<tr{kls(e)}><td>{tanggal(e["waktu"])}</td><td>{mag(e["mag"])}</td>'
            f'<td>{"" if e["kedalaman"] is None else angka(e["kedalaman"], 0)}</td><td>{escape(tempat(e.get("tempat")))}</td>'
            f'<td>{escape((e.get("kelas") or "-").replace("_", " "))}</td>'
            f'<td>{"" if e.get("skor_zaliapin") is None else angka(e["skor_zaliapin"], 2)}</td>'
            f'<td>{"" if e.get("p_dipicu_etas") is None else angka(e["p_dipicu_etas"], 2)}</td>'
            f'<td>{escape(e["sumber"])}</td></tr>' for e in anggota)
        luar = []
        for r in self.relasi_anak[utama["id"]] + self.relasi_induk[utama["id"]]:
            if r["metode"] in ("struktur_sama", "coulomb"):
                lain = self.gempa.get(r["induk"] if r["anak"] == utama["id"] else r["anak"])
                if lain and lain.get("klaster") != k["id"]:
                    arah = "sebelum" if r["anak"] == utama["id"] else "sesudah"
                    ket = NAMA_METODE[r["metode"]] + (
                        f": {angka(r['dcfs_bar'], 2)} bar ({r['kelas_coulomb']})" if r["metode"] == "coulomb" else "")
                    tautan = (f'<a href="{escape(lain["klaster"])}.html">{tanggal(lain["waktu"], jam=False)}</a>'
                              if lain.get("klaster") else tanggal(lain["waktu"], jam=False))
                    luar.append(f"<tr><td>{tautan}</td><td>{mag(lain['mag'])}</td><td>{escape(tempat(lain.get('tempat')))}</td>"
                                f"<td>{arah}</td><td>{ket}</td><td>{angka(r['jarak_km'], 0)} km</td></tr>")
        titik = [[e["lat"], e["lon"], e["mag"], e["id"] == utama["id"]] for e in anggota]
        isi = f"""<main class="isi">
<p class="kecil"><a href="index.html">&larr; Semua klaster</a></p>
<h1>{mag(utama['mag'])} {escape(tempat(utama.get('tempat')))}</h1>
<p class="kecil">{tanggal(utama['waktu'])} · {k['jumlah']} gempa dalam klaster · {tanggal(k['mulai'], jam=False)} – {tanggal(k['selesai'], jam=False)} · ID {escape(k['id'])}</p>
<div id="peta-kecil"></div>
<section class="narasi">{self.narasi(k)}</section>
<h2>Gempa dalam klaster</h2>
{catatan_tabel}
<table class="tabel"><thead><tr><th>Waktu</th><th>M</th><th>Kedalaman (km)</th><th>Lokasi</th><th>Kelas</th><th>Skor Zaliapin</th><th>Peluang dipicu (ETAS)</th><th>Sumber data</th></tr></thead>
<tbody>{baris}</tbody></table>
{"<h2>Keterkaitan dengan gempa di luar klaster</h2><table class='tabel'><thead><tr><th>Gempa</th><th>M</th><th>Lokasi</th><th>Terjadi</th><th>Metode</th><th>Jarak</th></tr></thead><tbody>" + "".join(luar) + "</tbody></table>" if luar else ""}
<p class="kecil">Cara mengutip: “Jejak Gempa, klaster {escape(k['id'])}, diakses {tanggal(self.h['meta']['dibuat'], jam=False)}.” Lihat <a href="../metodologi.html">metodologi</a> untuk batasan metode.</p>
</main>
<script src="../static/vendor/leaflet/leaflet.js"></script>
<script>
const t={json.dumps(titik)};const p=L.map('peta-kecil');L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png',{{maxZoom:12,attribution:'&copy; OpenStreetMap'}}).addTo(p);
const g=L.featureGroup(t.map(([a,b,m,u])=>L.circleMarker([a,b],{{radius:2+(m-4)*2.5,color:u?'#b3261e':'#1d4e89',weight:u?3:1,fillOpacity:.5}}))).addTo(p);
p.fitBounds(g.getBounds().pad(.3),{{maxZoom:9}});
</script>"""
        kepala = '<link rel="stylesheet" href="../static/vendor/leaflet/leaflet.css">'
        return self.halaman(f"{mag(utama['mag'])} {tempat(utama.get('tempat'))}", isi, akar="../", kepala=kepala)

    # ------------------------------------------------------------ metodologi & unduh
    def _metodologi(self) -> str:
        m = self.h["meta"]
        par = m["parameter"]
        etas_m = m.get("etas")
        if etas_m and not etas_m.get("andal"):
            etas_teks = ("<p><b>Model ETAS saat ini tidak lolos uji kelayakan dan hasilnya tidak ditampilkan</b> ("
                         + escape("; ".join(etas_m.get("alasan_tidak_andal") or ["tidak diketahui"]))
                         + "). Model dilatih ulang tiap pekan.</p>")
        else:
            etas_teks = None
        etas_teks = etas_teks or ("<p>Parameter ETAS belum dilatih.</p>" if not etas_m else
                     "<table class='tabel'><tr><th>Parameter</th><th>Nilai</th></tr>" + "".join(
                         f"<tr><td>{k}</td><td>{v:.4g}</td></tr>" for k, v in etas_m["parameter"].items())
                     + f"</table><p class='kecil'>Dilatih {tanggal(etas_m['dilatih'])} pada {etas_m['n_pelatihan']} gempa; "
                       f"rasio percabangan perkiraan {angka(etas_m['rasio_cabang_perkiraan'], 2)}.</p>")
        isi = f"""<main class="isi teks">
<h1>Metodologi</h1>
<p>Jejak Gempa memperkirakan keterkaitan antargempa di Indonesia dengan lima metode yang saling melengkapi.
Setiap metode menjawab pertanyaan berbeda, dan hasilnya bisa tidak sepakat. Ketidaksepakatan itu sengaja ditampilkan.</p>

<h2>Data</h2>
<ul>
<li><b>USGS ComCat</b> (FDSN): katalog utama, M&ge;{angka(par['mag_lengkap'])} sejak 1973, wilayah {m['wilayah_konteks']['lat']}° lintang dan {m['wilayah_konteks']['lon']}° bujur. Mekanisme fokus dari produk moment tensor (termasuk GCMT).</li>
<li><b>BMKG</b> (data.bmkg.go.id): gempa terkini Indonesia, diarsipkan sendiri sejak proyek berjalan. Gempa BMKG dan USGS dengan selisih &le;{self._g('detik')} detik dan &le;{self._g('km')} km dianggap sama; lokasi dan magnitudo utama dari USGS demi konsistensi lintas negara, nilai BMKG tetap disimpan.</li>
<li><b>Slab2</b> (Hayes dkk. 2018): geometri zona subduksi. <b>GEM Global Active Faults</b> (Styron &amp; Pagani 2020): jejak sesar aktif. Cakupan sesar darat Indonesia di GEM masih terbatas; peta PuSGeN 2017 akan ditambahkan bila tersedia dalam format terbuka.</li>
</ul>
<p>Jumlah gempa dianalisis: {m['jumlah_gempa_dianalisis']}. Mekanisme fokus tersedia: {m.get('mekanisme_fokus', 0)}.</p>

<h2>1. Zaliapin &amp; Ben-Zion (2013): ruang-waktu</h2>
<p>Untuk tiap gempa dicari "induk" terdekat dalam ruang-waktu-magnitudo: η = t·r<sup>{par['zaliapin']['df']}</sup>·10<sup>−{par['zaliapin']['b']}·m</sup>.
Sebaran log η terbelah dua (terklaster dan latar); batasnya diambil dari campuran dua Gaussian. Nilai saat ini: log<sub>10</sub> η<sub>0</sub> = {m['log_eta0']}.
Skor adalah peluang posterior termasuk kelompok terklaster. Penjaga jarak: tidak mengaitkan gempa yang terpisah lebih dari
{angka(par['zaliapin']['batas_jarak']['faktor_rupture'])} × panjang rupture induk (minimum {par['zaliapin']['batas_jarak']['min_km']} km).</p>

<h2>2. Gardner &amp; Knopoff (1974): jendela</h2>
<p>Pembanding klasik: susulan adalah gempa lebih kecil di dalam jendela jarak dan waktu yang bergantung magnitudo gempa induk.</p>

<h2>3. Struktur sama (Slab2 + sesar aktif)</h2>
<p>Tiap gempa diberi kelas tektonik: antarmuka (megathrust, &plusmn;{par['struktur']['toleransi_slab_km']} km dari permukaan slab, slab &le;{par['struktur']['antarmuka_maks_km']} km),
intraslab, lempeng atas, kerak, atau dalam. Gempa kerak dikaitkan ke sesar aktif dalam {par['struktur']['sesar_maks_km']} km.
Dua gempa M&ge;{angka(par['struktur']['mag_min_relasi'])} di struktur yang sama dikaitkan bila jaraknya &le; ½(L₁+L₂) + {par['struktur']['jarak_tambahan_km']} km.
<b>Artinya berbagi sumber, bukan saling memicu.</b> Inilah satu-satunya cara keterkaitan jarak jauh lintas negara ditampilkan, selain Coulomb.</p>

<h2>4. Perubahan tegangan Coulomb</h2>
<p>Dari setiap gempa M&ge;{angka(par['coulomb']['mag_min_sumber'])} yang punya mekanisme fokus, dihitung perubahan tegangan Coulomb (ΔCFS) di lokasi gempa sesudahnya
(hingga {par['coulomb']['selang_maks_tahun']} tahun). Dislokasi segitiga di setengah-ruang elastis (Nikkhoo &amp; Walter 2015),
modulus geser 30 GPa, rasio Poisson 0,25, gesekan efektif {angka(par['coulomb']['gesekan_efektif'])}. Ukuran rupture: Strasser dkk. (2010) untuk antarmuka, Wells &amp; Coppersmith (1994) untuk lainnya; slip seragam.
Kelas <i>naik</i>/<i>turun</i> hanya diberikan jika semua kombinasi bidang nodal sepakat dan |ΔCFS| &ge; {angka(par['coulomb']['ambang_bar'])} bar; selain itu <i>campuran</i>.
Penerima tanpa mekanisme diasumsikan bermekanisme sama dengan sumber. Arah perambatan rupture tidak diketahui dari mekanisme fokus saja; untuk rupture &ge; {par['coulomb']['L_min_ambigu_km']} km bidang dihitung di tiga posisi (bilateral, dan unilateral ke kedua arah strike) dan hasilnya harus sepakat.
Contoh: gempa Aceh 2004 merambat sekitar 1.300 km ke utara dari episenternya. Model ini hanya memberi ΔCFS positif di lokasi gempa Nias 2005 bila rupturenya merambat ke utara, sehingga pasangan itu digolongkan <i>campuran</i>. Studi dengan model slip terbalik (McCloskey dkk. 2005) menemukan kenaikan tegangan.
Keterbatasan: slip seragam (bukan model slip terbalik), tanpa efek poroelastik dan pasca-gempa.</p>

<h2>5. ETAS</h2>
<p>Model Epidemic-Type Aftershock Sequence ruang-waktu (Ogata 1998; Zhuang dkk. 2002), dilatih mingguan dengan kemungkinan maksimum pada
{par['etas']['tahun_pelatihan']} tahun terakhir. Hasilnya peluang tiap gempa dipicu gempa lain dan peluang tiap calon induk. Pasangan dibatasi Δt &le; {par['etas']['t_maks_hari']} hari
dan r &le; {par['etas']['r_maks_km']} km; efek tepi wilayah diabaikan.</p>
{etas_teks}

<h2>Batasan umum</h2>
<ul>
<li>Keterkaitan statistik bukan bukti sebab-akibat. Keterkaitan fisis (Coulomb) bergantung pada asumsi geometri.</li>
<li>Kelengkapan katalog berbeda antarwilayah dan antarwaktu; analisis memakai M&ge;{angka(par['mag_lengkap'])} untuk mengurangi bias.</li>
<li>Magnitudo dan lokasi berubah ketika katalog direvisi; hasil dihitung ulang tiap pembaruan.</li>
<li>Bukan prediksi. Peringatan dini tsunami dan informasi resmi hanya dari BMKG.</li>
</ul>

<h2>Rujukan</h2>
<ul class="kecil">
<li>Gardner, J. K., &amp; Knopoff, L. (1974). BSSA 64(5), 1363–1367.</li>
<li>Hayes, G. P., dkk. (2018). Slab2, a comprehensive subduction zone geometry model. Science 362, 58–61.</li>
<li>McCloskey, J., Nalbant, S. S., &amp; Steacy, S. (2005). Earthquake risk from co-seismic stress. Nature 434, 291.</li>
<li>King, G. C. P., Stein, R. S., &amp; Lin, J. (1994). Static stress changes and the triggering of earthquakes. BSSA 84(3), 935–953.</li>
<li>Nikkhoo, M., &amp; Walter, T. R. (2015). Triangular dislocation: an analytical, artefact-free solution. GJI 201(2), 1119–1141.</li>
<li>Ogata, Y. (1998). Space-time point-process models for earthquake occurrences. AISM 50, 379–402.</li>
<li>Strasser, F. O., Arango, M. C., &amp; Bommer, J. J. (2010). Scaling of the source dimensions of interface and intraslab subduction-zone earthquakes. SRL 81(6), 941–950.</li>
<li>Styron, R., &amp; Pagani, M. (2020). The GEM Global Active Faults Database. Earthquake Spectra 36(1_suppl), 160–180.</li>
<li>Wells, D. L., &amp; Coppersmith, K. J. (1994). BSSA 84(4), 974–1002.</li>
<li>Zaliapin, I., &amp; Ben-Zion, Y. (2013). Earthquake clusters in southern California I. JGR 118, 2847–2864.</li>
<li>Zhuang, J., Ogata, Y., &amp; Vere-Jones, D. (2002). Stochastic declustering of space-time earthquake occurrences. JASA 97, 369–380.</li>
</ul>
</main>"""
        return self.halaman("Metodologi", isi)

    def _g(self, k):
        return self.h["meta"].get("gabung", {}).get(k, {"detik": 30, "km": 50}[k])

    def _unduh(self) -> str:
        m = self.h["meta"]
        isi = f"""<main class="isi teks">
<h1>Unduh data</h1>
<p>Semua hasil bebas dipakai dengan menyebut sumber. Data diperbarui tiap 30 menit; parameter ETAS tiap pekan.</p>
<table class="tabel">
<tr><td><a href="unduh/gempa.csv">gempa.csv</a></td><td>Katalog gabungan USGS + BMKG: induk Zaliapin/GK, skor, klaster, kelas tektonik, zona slab, sesar terdekat, mekanisme, peluang dipicu ETAS</td></tr>
<tr><td><a href="unduh/relasi.csv">relasi.csv</a></td><td>Pasangan induk → anak per metode (zaliapin, gardner_knopoff, struktur_sama, coulomb, etas) dengan jarak, selang, skor/ΔCFS</td></tr>
<tr><td><a href="unduh/klaster.csv">klaster.csv</a></td><td>Ringkasan klaster</td></tr>
<tr><td><a href="unduh/keterkaitan.geojson">keterkaitan.geojson</a></td><td>Titik dan garis untuk QGIS atau peta web</td></tr>
<tr><td><a href="unduh/meta.json">meta.json</a></td><td>Parameter lengkap, versi metode ({escape(str(m['versi_metode']))}), ambang, parameter ETAS</td></tr>
</table>
<p>Kode sumber dan riwayat data ada di repositori GitHub proyek ini, sehingga setiap hasil dapat direproduksi.</p>
</main>"""
        return self.halaman("Unduh data", isi)
