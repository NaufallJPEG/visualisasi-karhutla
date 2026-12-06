"""Membaca dan menormalkan data sebaran titik panas (hotspot) karhutla.

Format file yang dipakai saat ini (sheet "Detail"):
    Provinsi | Kab Kota | Kecamatan | Desa | Tanggal | Waktu |
    Satelit | Confidence | Latitude | Longitude

Kalau nanti file diganti dan nama kolomnya berbeda, cukup ubah dict KOLOM
di bawah. Nilai boleh berupa satu nama atau daftar nama alternatif.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter

DEFAULT_FILE = Path(__file__).with_name("sebaran-hotspot.xlsx")
DEFAULT_SHEET = "Detail"
BO_FILE = Path(__file__).with_name("bo.json")

# nama internal -> nama kolom di file (boleh beberapa alternatif)
KOLOM: dict[str, str | list[str]] = {
    "provinsi": ["Provinsi", "Propinsi"],
    "kab_kota": ["Kab Kota", "Kabupaten Kota", "Kabupaten/Kota", "Kabupaten"],
    "kecamatan": ["Kecamatan"],
    "desa": ["Desa", "Kelurahan", "Desa/Kelurahan"],
    "tanggal": ["Tanggal", "Tanggal Kejadian", "Date"],
    "waktu": ["Waktu", "Jam", "Time"],
    "satelit": ["Satelit", "Satellite"],
    "confidence": ["Confidence", "Keyakinan", "Tingkat Keyakinan"],
    "lat": ["Latitude", "Lintang", "Lat", "Y"],
    "lon": ["Longitude", "Bujur", "Lon", "Long", "X"],
}

# kolom yang wajib ada supaya globe bisa digambar
WAJIB = ("lat", "lon")

URUTAN_CONFIDENCE = ["Low", "Medium", "High"]

BULAN_ID = {
    1: "Januari", 2: "Februari", 3: "Maret", 4: "April", 5: "Mei", 6: "Juni",
    7: "Juli", 8: "Agustus", 9: "September", 10: "Oktober", 11: "November",
    12: "Desember",
}


def _kunci(nama: object) -> str:
    """Normalisasi nama kolom: huruf kecil, tanpa spasi/tanda baca."""
    return re.sub(r"[^a-z0-9]+", "", str(nama).lower())


def _cari_kolom(df: pd.DataFrame, alternatif: str | list[str]) -> str | None:
    """Cari nama kolom asli di dataframe berdasarkan daftar alternatif."""
    alternatif = [alternatif] if isinstance(alternatif, str) else alternatif
    asli = list(df.columns)

    for nama in alternatif:
        if nama in asli:
            return nama

    lookup = {_kunci(c): c for c in asli}
    for nama in alternatif:
        if _kunci(nama) in lookup:
            return lookup[_kunci(nama)]
    return None


def _baca_mentah(path: Path, sheet: str) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"File data tidak ditemukan: {path}")

    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        try:
            return pd.read_excel(path, sheet_name=sheet)
        except ValueError as err:
            tersedia = pd.ExcelFile(path).sheet_names
            raise ValueError(
                f"Sheet {sheet!r} tidak ada di {path.name}. "
                f"Sheet yang tersedia: {tersedia}"
            ) from err
    if suffix in {".csv", ".txt", ".tsv"}:
        # sep=None + engine="python" mendeteksi pemisah , ; atau tab
        return pd.read_csv(
            path, sep=None, engine="python", decimal=",", encoding="utf-8-sig"
        )
    raise ValueError(
        f"Format file {suffix!r} belum didukung. Gunakan .xlsx, .xls, atau .csv."
    )


def load_hotspots(
    path: str | Path = DEFAULT_FILE, sheet: str = DEFAULT_SHEET
) -> pd.DataFrame:
    """Baca file hotspot dan kembalikan dataframe yang sudah rapi.

    Kolom hasil: provinsi, kab_kota, kecamatan, desa, tanggal (datetime),
    tanggal_teks, waktu, satelit, confidence, lat, lon.
    """
    path = Path(path)
    mentah = _baca_mentah(path, sheet)

    # buang baris kosong dan spasi berlebih pada nama kolom
    mentah = mentah.dropna(how="all")
    mentah.columns = [str(c).strip() for c in mentah.columns]

    peta: dict[str, str | None] = {k: _cari_kolom(mentah, v) for k, v in KOLOM.items()}

    hilang = [k for k in WAJIB if peta.get(k) is None]
    if hilang:
        raise KeyError(
            f"Kolom wajib tidak ditemukan: {hilang}. "
            f"Kolom yang ada di file: {list(mentah.columns)}. "
            "Sesuaikan dict KOLOM di data_loader.py."
        )

    data = pd.DataFrame(index=mentah.index)
    for internal, kolom_asli in peta.items():
        if kolom_asli is None:
            data[internal] = "-"
        else:
            data[internal] = mentah[kolom_asli]

    # --- koordinat -------------------------------------------------------
    for k in ("lat", "lon"):
        data[k] = pd.to_numeric(
            data[k].astype(str).str.replace(",", ".", regex=False), errors="coerce"
        )
    data = data.dropna(subset=["lat", "lon"]).copy()
    data = data[data["lat"].between(-90, 90) & data["lon"].between(-180, 360)]

    # longitude 0..360 (mis. 117) -> -180..180
    data.loc[data["lon"] > 180, "lon"] -= 360

    # --- tanggal & waktu -------------------------------------------------
    teks_tanggal = data["tanggal"].astype(str).str.strip()
    data["tanggal_teks"] = teks_tanggal
    data["tanggal"] = pd.to_datetime(teks_tanggal, errors="coerce", dayfirst=True)

    data["waktu"] = (
        data["waktu"].astype(str).str.strip().replace({"nan": "-", "None": "-"})
    )

    # --- atribut lain ----------------------------------------------------
    for k in ("provinsi", "kab_kota", "kecamatan", "desa", "satelit"):
        data[k] = (
            data[k].astype(str).str.strip().replace({"nan": "-", "None": "-"})
        )

    data["confidence"] = (
        data["confidence"].astype(str).str.strip().str.title()
    )
    data["confidence"] = pd.Categorical(
        data["confidence"], categories=URUTAN_CONFIDENCE, ordered=True
    )

    data = data.reset_index(drop=True)
    return data[list(KOLOM) + ["tanggal_teks"]]


def judul_tanggal(df: pd.DataFrame) -> str:
    """Tanggal data dalam bahasa Indonesia, mis. '23 Oktober 2026'."""
    tgl = df["tanggal"].dropna()
    if tgl.empty:
        return "Tanggal tidak diketahui"

    unik = sorted(tgl.dt.date.unique())
    if len(unik) == 1:
        t = unik[0]
        return f"{t.day} {BULAN_ID[t.month]} {t.year}"

    awal, akhir = unik[0], unik[-1]
    if (awal.year, awal.month) == (akhir.year, akhir.month):
        return (
            f"{awal.day}\u2013{akhir.day} {BULAN_ID[akhir.month]} {akhir.year}"
        )
    return (
        f"{awal.day} {BULAN_ID[awal.month]} {awal.year} \u2013 "
        f"{akhir.day} {BULAN_ID[akhir.month]} {akhir.year}"
    )


def ringkasan(df: pd.DataFrame) -> str:
    """Ringkasan singkat isi data untuk dicetak di terminal."""
    baris = [f"Jumlah titik hotspot : {len(df):,}".replace(",", ".")]

    tgl = df["tanggal"].dropna()
    if not tgl.empty:
        baris.append(f"Rentang tanggal     : {judul_tanggal(df)}")

    if df["lat"].notna().any():
        baris.append(
            "Rentang koordinat   : "
            f"lat {df['lat'].min():.2f}..{df['lat'].max():.2f}, "
            f"lon {df['lon'].min():.2f}..{df['lon'].max():.2f}"
        )

    if (df["provinsi"] != "-").any():
        baris.append(f"Provinsi            : {df['provinsi'].nunique()}")

    if (df["satelit"] != "-").any():
        sebaran = df["satelit"].value_counts()
        baris.append(
            "Satelit             : "
            + ", ".join(f"{k} {v:,}".replace(",", ".") for k, v in sebaran.items())
        )

    if df["confidence"].notna().any():
        sebaran = df["confidence"].value_counts()
        baris.append(
            "Confidence          : "
            + ", ".join(f"{k} {v:,}".replace(",", ".") for k, v in sebaran.items())
        )

    return "\n".join(baris)


def buat_heatmap_kde(
    df: pd.DataFrame,
    resolusi_lon: int = 720,
    resolusi_lat: int = 360,
    sigma: float = 2.0,
):
    """Bangun grid densitas kernel Gaussian untuk heat overlay thermal."""
    lon = np.linspace(-180, 180, resolusi_lon)
    lat = np.linspace(-90, 90, resolusi_lat)
    grid_lon, grid_lat = np.meshgrid(lon, lat)
    hist = np.zeros((resolusi_lat, resolusi_lon), dtype=float)

    if len(df) == 0:
        return hist, lon, lat, grid_lon, grid_lat

    # binning
    lon_idx = ((df["lon"].values + 180) / 360 * (resolusi_lon - 1)).astype(int)
    lat_idx = ((df["lat"].values + 90) / 180 * (resolusi_lat - 1)).astype(int)
    lon_idx = np.clip(lon_idx, 0, resolusi_lon - 1)
    lat_idx = np.clip(lat_idx, 0, resolusi_lat - 1)

    for i in range(len(df)):
        hist[lat_idx[i], lon_idx[i]] += 1.0

    # gaussian smoothing
    if sigma > 0:
        hist = gaussian_filter(hist, sigma=sigma, mode="wrap")

    return hist, lon, lat, grid_lon, grid_lat


def load_rekap_bo(path: str | Path = BO_FILE):
    """Load data rekap kebakaran per kab/kota dari bo.json (2 tahun)."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"File tidak ditemukan: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    hasil = []
    for idx, arr in enumerate(data):
        df = pd.DataFrame(arr)
        df = df.rename(columns={
            "NamaKabupatenKota": "nama",
            "JumlahKebakaran": "kebakaran",
            "TotalLuas": "luas",
            "JumlahKerugian": "kerugian",
        })
        df["tahun"] = idx + 1
        df["nama_norm"] = df["nama"].astype(str).str.strip().str.upper()
        hasil.append(df)
    return hasil
