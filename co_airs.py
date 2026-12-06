"""Peta karbon monoksida (CO) AIRS 500 hPa (~18.000 ft) dari NASA GIBS,
rata-rata/komposit 3 hari, ditumpuk dengan titik hotspot.

Data yang ditampilkan Eyes on the Earth berasal dari layanan citra NASA GIBS,
jadi yang diambil di sini adalah citra peta (WMS), bukan tabel angka.
Butuh koneksi internet.
"""

from __future__ import annotations

import io
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from plot3d_matplotlib import _baca

WMS = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"
LAYER_CO = "AIRS_L2_Carbon_Monoxide_500hPa_Volume_Mixing_Ratio_Day"
LAYER_PANTAI = "Coastlines_15m"
BBOX = (94.0, -12.0, 142.0, 8.0)  # lon_min, lat_min, lon_max, lat_max (Indonesia)
LEBAR, TINGGI = 960, 400


def _ambil_png(layer: str, tanggal: date | None):
    from PIL import Image

    param = {
        "SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.1.1",
        "LAYERS": layer, "STYLES": "", "SRS": "EPSG:4326",
        "BBOX": ",".join(str(v) for v in BBOX),
        "WIDTH": LEBAR, "HEIGHT": TINGGI,
        "FORMAT": "image/png", "TRANSPARENT": "TRUE",
    }
    if tanggal is not None:
        param["TIME"] = tanggal.isoformat()
    url = WMS + "?" + urllib.parse.urlencode(param)
    with urllib.request.urlopen(url, timeout=40) as resp:
        isi = resp.read()
    return Image.open(io.BytesIO(isi)).convert("RGBA")


def _komposit_3_hari(akhir: date):
    """Gabungkan 3 hari: hari terbaru di atas, hari sebelumnya mengisi celah
    antar-lintasan satelit (mirip rata-rata 3 hari untuk menutup gap data)."""
    from PIL import Image

    hasil = Image.new("RGBA", (LEBAR, TINGGI), (0, 0, 0, 0))
    for selisih in (2, 1, 0):  # tua -> baru
        hari = akhir - timedelta(days=selisih)
        try:
            img = _ambil_png(LAYER_CO, hari)
        except Exception as err:  # satu hari gagal tidak menggagalkan semuanya
            print(f"[CO] {hari}: gagal diambil ({err})")
            continue
        hasil = Image.alpha_composite(hasil, img)
    return hasil


def buat_peta_co(file, sheet="Detail", tanggal=None, simpan=None, tampilkan=True) -> None:
    import matplotlib

    if not tampilkan:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if isinstance(tanggal, str):
        akhir = datetime.strptime(tanggal, "%Y-%m-%d").date()
    else:
        akhir = date.today() - timedelta(days=1)  # data terbaru biasanya H-1

    fig, ax = plt.subplots(figsize=(11, 5))
    ax.set_facecolor("#0b1020")
    extent = (BBOX[0], BBOX[2], BBOX[1], BBOX[3])

    try:
        ax.imshow(_komposit_3_hari(akhir), extent=extent, aspect="auto", zorder=1)
    except Exception as err:
        print(f"[CO] Gagal mengambil data NASA GIBS: {err}")
    try:
        ax.imshow(_ambil_png(LAYER_PANTAI, None), extent=extent, aspect="auto", zorder=2)
    except Exception:
        pass  # garis pantai hanya pemanis

    try:
        df = _baca(Path(file), sheet)
        ax.scatter(df["Longitude"], df["Latitude"], s=3, c="red", alpha=0.7,
                   label=f"Hotspot ({len(df)})", zorder=3)
        ax.legend(loc="upper right")
    except Exception as err:
        print(f"[CO] Titik hotspot tidak ditumpuk: {err}")

    ax.set_xlim(BBOX[0], BBOX[2])
    ax.set_ylim(BBOX[1], BBOX[3])
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title(
        f"CO AIRS 500 hPa (~18.000 ft), komposit 3 hari s.d. {akhir:%d-%m-%Y} "
        "(sumber: NASA GIBS)"
    )
    plt.tight_layout()
    if simpan:
        plt.savefig(simpan, dpi=150)
    if tampilkan:
        plt.show()