# Visualisasi 3D Sebaran Titik Panas (Hotspot) Karhutla

Aplikasi visualisasi 3D interaktif untuk memetakan sebaran titik panas (hotspot) kebakaran hutan dan lahan (karhutla) di Indonesia. Dibangun dengan Python, PyVista/VTK, dan Matplotlib.

![Preview Cyber Globe](screenshots/preview_cyber.png)

## Fitur Utama

- **Globe 3D Cyber-Thermal** — Globe interaktif bergaya "feeling globe" dengan batang (spike) cahaya per sel area, tinggi batang merepresentasikan kepadatan hotspot, dan warna menunjukkan tingkat *confidence* (Low / Medium / High). Mendukung filter kategori, auto-rotate, dan animasi denyut.
- **Globe 3D Standar** — Tampilan globe klasik dengan pewarnaan titik berdasarkan confidence atau seragam.
- **Choropleth Cyber Jawa Barat** — Peta 3D ekstrusi per kabupaten/kota di Jawa Barat berdasarkan rekap kebakaran (jumlah kejadian, luas terbakar, atau estimasi kerugian) dari `bo.json`.
- **Plot 3D Matplotlib** — Scatter 3D (Longitude, Latitude, Confidence) yang berjalan paralel di jendela terpisah.
- **Peta CO NASA AIRS** — Peta sebaran karbon monoksida (CO) 500 hPa dari NASA AIRS (komposit 3 hari) yang di-overlay dengan titik hotspot.

## Screenshot

| Cyber Globe | Globe Standar |
|---|---|
| ![Cyber](screenshots/preview_cyber.png) | ![Standar](screenshots/preview.png) |

| Choropleth Jawa Barat | Plot 3D Matplotlib |
|---|---|
| ![Choropleth](screenshots/choropleth_preview.png) | ![Plot 3D](screenshots/plot_hotspot_3d.png) |

## Struktur Proyek

```text
.
├── assets/
│   ├── earth-blue-marble.jpg      # Tekstur Bumi (diunduh otomatis jika tidak ada)
│   └── jabar_kabkota.geojson      # Batas wilayah kab/kota Jawa Barat
├── screenshots/                   # Screenshot untuk dokumentasi
├── bo.json                        # Data rekap kebakaran per kab/kota (Jawa Barat)
├── choropleth_cyber.py            # Mode choropleth 3D cyber-thermal
├── co_airs.py                     # Peta CO NASA AIRS + overlay hotspot
├── data_loader.py                 # Pembacaan & normalisasi data hotspot/rekap
├── globe_view.py                  # Globe 3D mode standar
├── globe_view_cyber.py            # Globe 3D mode cyber-thermal
├── main.py                        # Entry point / CLI
├── plot3d_matplotlib.py           # Plot 3D matplotlib
├── requirements.txt               # Dependensi Python
└── sebaran-hotspot.xlsx           # Contoh data hotspot (sheet "Detail")
```

## Prasyarat

- Python 3.10+ (disarankan)
- Koneksi internet (opsional): untuk mengunduh tekstur Bumi pertama kali dan untuk fitur peta CO NASA AIRS

## Instalasi

```bash
# 1. Clone repository
git clone https://github.com/NaufallJPEG/visualisasi-karhutla.git
cd visualisasi-karhutla

# 2. (Opsional) buat virtual environment
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

# 3. Install dependensi
pip install -r requirements.txt
```

> **Catatan:** `pyvista` membutuhkan backend VTK. Pada sebagian lingkungan, instalasi VTK bisa memerlukan wheel yang sesuai dengan versi Python Anda.

## Cara Menjalankan

```bash
# Mode default (cyber globe + plot 3D + peta CO)
python main.py

# Mode cyber saja (tanpa plot 3D matplotlib & tanpa peta CO)
python main.py --mode cyber --no-plot3d --no-co

# Mode standar
python main.py --mode standar

# Choropleth 3D rekap kebakaran Jawa Barat
python main.py --mode choropleth-cyber --tahun 1 --metric kebakaran

# Simpan screenshot tanpa membuka jendela
python main.py --mode cyber --no-plot3d --no-co --screenshot output.png
```

### Opsi CLI

| Opsi | Keterangan | Default |
|---|---|---|
| `--file` | Path file data hotspot (`.xlsx`/`.csv`) | `sebaran-hotspot.xlsx` |
| `--sheet` | Nama sheet Excel | `Detail` |
| `--mode` | `cyber`, `standar`, `choropleth-cyber` | `cyber` |
| `--tahun` | Tahun rekap `bo.json` (mode choropleth) | `1` |
| `--metric` | `kebakaran`, `luas`, `kerugian` (mode choropleth) | `kebakaran` |
| `--warna` | `confidence` / `seragam` (mode standar) | `confidence` |
| `--ukuran-titik` | Ukuran titik/spike | `8` |
| `--thermal` | `glow`, `overlay`, `both`, `off` (mode cyber) | `both` |
| `--no-auto-rotate` | Matikan rotasi otomatis | aktif |
| `--no-plot3d` | Matikan jendela plot 3D matplotlib | aktif |
| `--no-co` | Matikan peta CO NASA AIRS | aktif |
| `--tanggal-co` | Tanggal akhir komposit CO (`YYYY-MM-DD`) | kemarin |
| `--screenshot` | Simpan render ke PNG (tanpa jendela) | - |

## Format Data

Aplikasi membaca file Excel/CSV dengan kolom berikut (nama kolom fleksibel, lihat `KOLOM` di `data_loader.py`):

| Kolom | Contoh |
|---|---|
| Provinsi | KALIMANTAN TENGAH |
| Kab Kota | KOTAWARINGIN TIMUR |
| Kecamatan | ... |
| Desa | ... |
| Tanggal | 2026-10-23 |
| Waktu | 13:45 |
| Satelit | NASA-MODIS |
| Confidence | High / Medium / Low |
| Latitude | -2.123 |
| Longitude | 113.456 |

Kolom wajib: **Latitude** dan **Longitude**.

## Teknologi

- [PyVista](https://pyvista.org/) / [VTK](https://vtk.org/) — rendering 3D globe interaktif
- [Pandas](https://pandas.pydata.org/) & [NumPy](https://numpy.org/) — pengolahan data
- [Matplotlib](https://matplotlib.org/) — plot 3D pendukung
- [SciPy](https://scipy.org/) — smoothing heatmap (Gaussian filter)
- [OpenPyXL](https://openpyxl.readthedocs.io/) — pembacaan file Excel

## Lisensi

Proyek ini didistribusikan di bawah lisensi MIT. Lihat file [LICENSE](LICENSE).
