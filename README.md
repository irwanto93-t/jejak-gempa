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
| 2 | Kesamaan segmen: Slab2 (subduksi), PuSGeN 2017 + GEM Global Active Faults (sesar) | rencana |
| 3 | Transfer tegangan Coulomb (Okada 1992) untuk M ≥ 6 dengan mekanisme fokus | rencana |
| 4 | ETAS, peluang "dipicu" per gempa (dihitung ulang mingguan) | rencana |
| — | Peta interaktif dan halaman per klaster untuk jurnalis | rencana |

**Penjaga jarak:** metode ruang-waktu tidak mengaitkan dua gempa yang terpisah lebih jauh dari `max(1,5 × panjang rupture induk, 100 km)` (panjang rupture: Wells & Coppersmith 1994). Keterkaitan jarak jauh hanya boleh lewat fase 2 atau 3.

## Keluaran (`public/unduh/`)

| Berkas | Isi |
|---|---|
| `gempa.csv` | Katalog gabungan, induk Zaliapin/GK, skor, klaster |
| `relasi.csv` | Pasangan induk → anak per metode |
| `klaster.csv` | Ringkasan klaster |
| `keterkaitan.geojson` | Titik dan garis untuk QGIS/peta web |
| `meta.json` | Parameter, versi metode, ambang η₀, model campuran |

## Menyiapkan

1. Aktifkan **Settings → Pages → Source: GitHub Actions**.
2. Jalankan workflow **Isi arsip historis USGS** sekali (bawaan sejak 1973).
3. Workflow **Perbarui data gempa** berjalan otomatis tiap 30 menit.

## Perintah lokal

```bash
pip install -r requirements.txt
python run.py ambil              # data terbaru USGS + BMKG
python run.py ambil-historis     # arsip USGS sejak 1973 (bisa diberi rentang: 2004-01-01 2006-01-01)
python run.py analisis           # tulis hasil ke public/unduh/
python -m unittest               # tes
```

## Rujukan

- Zaliapin, I., & Ben-Zion, Y. (2013). Earthquake clusters in southern California I. *JGR Solid Earth* 118, 2847–2864.
- Gardner, J. K., & Knopoff, L. (1974). Is the sequence of earthquakes in Southern California, with aftershocks removed, Poissonian? *BSSA* 64(5), 1363–1367.
- van Stiphout, T., Zhuang, J., & Marsan, D. (2012). Seismicity declustering. *CORSSA*.
- Wells, D. L., & Coppersmith, K. J. (1994). New empirical relationships among magnitude, rupture length… *BSSA* 84(4), 974–1002.
