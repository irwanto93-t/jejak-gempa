# Jejak Gempa

Perkiraan saling keterkaitan titik gempa di Indonesia, termasuk keterkaitan lintas batas negara lewat segmen sesar atau zona subduksi yang sama. Ditujukan untuk peneliti dan jurnalis.

> **Bukan prediksi gempa.** Keterkaitan di sini adalah perkiraan statistik (dan, di fase berikutnya, fisis). Informasi resmi gempa dan tsunami di Indonesia: BMKG.

## Cara kerja

```
USGS (FDSN) ──┐                                    ┌─► Zaliapin NN ───────┐
              ├─► data/usgs, data/bmkg ─► gabung ──┤                      ├─► public/unduh/ ─► GitHub Pages
BMKG (TEWS) ──┘   (arsip per tahun)      (≤30 s,   └─► Gardner-Knopoff ───┘   CSV, GeoJSON, meta
                                          ≤50 km)
```

- **Wilayah utama:** Indonesia (11,5° LS–6,5° LU, 94,5°–141,5° BT). Semua gempa ditampilkan.
- **Wilayah konteks:** 25° LS–25° LU, 85°–165° BT (Andaman–Myanmar, Filipina, PNG, Solomon, Timor–Australia utara). Gempa di sini ditampilkan hanya jika terkait dengan gempa di Indonesia.
- **Penggabungan:** gempa BMKG dan USGS dengan selisih ≤ 30 detik dan ≤ 50 km dianggap sama. Lokasi dan magnitudo utama diambil dari USGS supaya analisis konsisten lintas negara; nilai BMKG dan selisihnya tetap disimpan.
- **Magnitudo lengkap:** analisis memakai M ≥ 4,5 (`config/analisis.json`). Gempa BMKG yang lebih kecil tetap diarsipkan.

## Metode

| Fase | Metode | Status |
|---|---|---|
| 1 | Zaliapin & Ben-Zion (2013), tetangga terdekat ruang-waktu-magnitudo | ✅ |
| 1 | Gardner & Knopoff (1974), jendela, sebagai pembanding | ✅ |
| 2 | Kelas tektonik + kesamaan struktur: Slab2 (subduksi), GEM Global Active Faults (sesar) | ✅ (PuSGeN 2017 menyusul) |
| 3 | Perubahan tegangan Coulomb (dislokasi segitiga setengah-ruang, Nikkhoo & Walter 2015) untuk M ≥ 6 dengan mekanisme fokus | ✅ |
| 4 | ETAS ruang-waktu, peluang "dipicu" per gempa (dilatih mingguan, dengan uji kelayakan) | ✅ |
| — | Peta interaktif dan halaman per klaster (narasi bahasa awam) untuk jurnalis | ✅ |

**Penjaga jarak:** metode ruang-waktu tidak mengaitkan dua gempa yang terpisah lebih jauh dari `max(1,5 × panjang rupture induk, 100 km)` (panjang rupture: Wells & Coppersmith 1994). Keterkaitan jarak jauh hanya boleh lewat fase 2 atau 3.

## Fase 2: kelas tektonik dan struktur yang sama

Setiap gempa diberi kelas berdasarkan posisinya terhadap permukaan slab Slab2 (Hayes dkk. 2018):

| Kelas | Syarat |
|---|---|
| `antarmuka` | di dalam zona slab, ±20 km dari permukaan slab, slab ≤ 60 km (megathrust) |
| `intraslab` | di atau di bawah permukaan slab, bukan antarmuka |
| `lempeng_atas` | lebih dari 20 km di atas permukaan slab |
| `kerak` / `dalam` | di luar zona slab, ≤ 40 km / lebih dalam |

Gempa `kerak`/`lempeng_atas` dikaitkan ke jejak sesar aktif terdekat (≤ 20 km). Relasi **`struktur_sama`** menghubungkan dua gempa M ≥ 6 di antarmuka zona subduksi yang sama atau di segmen sesar yang sama, bila jaraknya ≤ ½(L₁ + L₂) + 200 km. Relasi ini berarti *berbagi struktur sumber*, bukan *memicu*. Pemicuan diuji di fase Coulomb/ETAS.

Zona Slab2 yang dipakai: `sum` (Sunda/Andaman), `phi`, `man`, `sul`, `cot`, `hal`, `png`, `sol`, `ryu`, `izu`.

**Catatan data sesar:** GEM Global Active Faults hanya memuat sedikit sesar darat Indonesia (terutama Sesar Sumatra, tanpa nama segmen). Peta sesar PuSGeN 2017 jauh lebih lengkap. Jika Anda punya versi GIS-nya, simpan sebagai `data/geometri/sesar_pusgen.geojson` (LineString dengan properti `id`, `nama`, `jenis`) dan analisis otomatis memakainya.

**Jika unduhan Slab2 gagal:** unduh manual dari ScienceBase (item `5aa1b00ee4b0b1c392e86467`), letakkan berkas `<zona>_slab2_dep_*.grd` dan `<zona>_slab2_clp_*.csv` di `data/geometri/slab2_mentah/`, lalu jalankan `python run.py ambil-geometri`.

## Fase 3: perubahan tegangan Coulomb

Dari setiap gempa M ≥ 6 yang punya mekanisme fokus (moment tensor USGS/GCMT) dihitung ΔCFS di lokasi gempa sesudahnya (≤ 10 tahun, jangkauan 3 × panjang rupture, 100–1.500 km). Bidang sumber berupa persegi panjang slip seragam: ukuran dari Strasser dkk. (2010) untuk antarmuka dan Wells & Coppersmith (1994) untuk lainnya. Dislokasinya dihitung dengan `cutde` (Nikkhoo & Walter 2015). Parameternya: μ = 30 GPa, ν = 0,25, μ' = 0,4.

- Bidang nodal yang ambigu dihitung semuanya. Kelas `naik`/`turun` hanya diberikan bila semua kombinasi sepakat dan |ΔCFS| ≥ 0,1 bar; selain itu `campuran`.
- Penerima tanpa mekanisme diasumsikan bermekanisme sama dengan sumber (ditandai di kolom `mekanisme_penerima`).
- Tanda dikunci oleh uji fisis (`tests/test_fisika.py`): tegangan turun di pusat rupture (*stress drop*) dan naik di perpanjangan ujungnya.

## Fase 4: ETAS

ETAS ruang-waktu (Ogata 1998) dilatih mingguan dengan kemungkinan maksimum pada 20 tahun terakhir. Kernel waktu dan ruang dipotong di 365 hari / 500 km lalu dinormalisasi ulang. Hasilnya peluang tiap gempa dipicu (`p_dipicu_etas`) dan peluang tiap calon induk (relasi `etas`, ρ ≥ 0,1).

**Uji kelayakan:** model tidak diterbitkan bila optimasi tidak konvergen, ada parameter di batas, atau rasio percabangan ≥ 1. Estimator diuji dengan katalog sintetis berparameter diketahui (`tests/test_fisika.py`).

## Situs

- **Peta** (`index.html`): titik diwarnai menurut kelas tektonik, garis keterkaitan per metode bisa dinyalakan/dimatikan, ditambah lapisan sesar dan batas zona subduksi.
- **Klaster** (`klaster/`): satu halaman per klaster, berisi narasi bahasa Indonesia untuk jurnalis yang dibuat otomatis dari semua metode.
- **Metodologi** dan **Unduh data**.

## Keluaran (`public/unduh/`)

| Berkas | Isi |
|---|---|
| `gempa.csv` | Katalog gabungan, induk Zaliapin/GK, skor, klaster, kelas tektonik, zona slab, sesar terdekat |
| `relasi.csv` | Pasangan induk → anak per metode |
| `klaster.csv` | Ringkasan klaster |
| `keterkaitan.geojson` | Titik dan garis untuk QGIS/peta web |
| `meta.json` | Parameter, versi metode, ambang η₀, model campuran |

## Menyiapkan

1. Aktifkan **Settings → Pages → Source: GitHub Actions**.
2. Jalankan workflow **Isi arsip historis USGS** sekali (bawaan sejak 1973).
3. Jalankan workflow **Ambil geometri tektonik** dan **Ambil mekanisme fokus (semua)** sekali.
4. Workflow **Perbarui data gempa** berjalan tiap 30 menit; **Latih ETAS (mingguan)** tiap Minggu malam.

## Perintah lokal

```bash
pip install -r requirements.txt
python run.py ambil              # data terbaru USGS + BMKG
python run.py ambil-historis     # arsip USGS sejak 1973 (bisa diberi rentang: 2004-01-01 2006-01-01)
python run.py ambil-geometri     # Slab2 + sesar GEM ke data/geometri/
python run.py ambil-mekanisme    # mekanisme fokus USGS (M>=5.5)
python run.py latih-etas         # parameter ETAS ke data/etas.json
python run.py analisis           # analisis + bangun situs ke public/
python -m http.server -d public  # pratinjau
python -m unittest               # tes
```

## Rujukan

- Zaliapin, I., & Ben-Zion, Y. (2013). Earthquake clusters in southern California I. *JGR Solid Earth* 118, 2847–2864.
- Gardner, J. K., & Knopoff, L. (1974). Is the sequence of earthquakes in Southern California, with aftershocks removed, Poissonian? *BSSA* 64(5), 1363–1367.
- van Stiphout, T., Zhuang, J., & Marsan, D. (2012). Seismicity declustering. *CORSSA*.
- King, G. C. P., Stein, R. S., & Lin, J. (1994). Static stress changes and the triggering of earthquakes. *BSSA* 84(3), 935–953.
- Nikkhoo, M., & Walter, T. R. (2015). Triangular dislocation: an analytical, artefact-free solution. *GJI* 201(2), 1119–1141.
- Ogata, Y. (1998). Space-time point-process models for earthquake occurrences. *AISM* 50, 379–402.
- Strasser, F. O., Arango, M. C., & Bommer, J. J. (2010). *SRL* 81(6), 941–950.
- Hayes, G. P., dkk. (2018). Slab2, a comprehensive subduction zone geometry model. *Science* 362, 58–61.
- Styron, R., & Pagani, M. (2020). The GEM Global Active Faults Database. *Earthquake Spectra* 36(1_suppl), 160–180.
- Wells, D. L., & Coppersmith, K. J. (1994). New empirical relationships among magnitude, rupture length… *BSSA* 84(4), 974–1002.
