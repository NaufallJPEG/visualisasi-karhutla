"""Visualisasi 3D sebaran titik panas (hotspot) karhutla.

Contoh pemakaian:
    py main.py
    py main.py --mode choropleth-cyber
    py main.py --mode cyber
    py main.py --mode standar
    py main.py --no-plot3d        (tanpa jendela plot 3D matplotlib)
    py main.py --no-co            (tanpa peta CO NASA AIRS)
    py main.py --tanggal-co 2026-10-23
"""

from __future__ import annotations

import argparse
import multiprocessing as mp
import sys
from pathlib import Path

from data_loader import DEFAULT_FILE, DEFAULT_SHEET, load_hotspots, load_rekap_bo, ringkasan
from globe_view import buat_globe
from globe_view_cyber import buat_globe_cyber
from choropleth_cyber import buat_choropleth_cyber
from plot3d_matplotlib import buat_plot_3d
from co_airs import buat_peta_co


def _argumen() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Visualisasi 3D Karhutla."
    )
    parser.add_argument(
        "--file",
        default=str(DEFAULT_FILE),
        help=f"File data hotspot (.xlsx/.csv). Default: {DEFAULT_FILE.name}",
    )
    parser.add_argument(
        "--sheet",
        default=DEFAULT_SHEET,
        help=f"Nama sheet Excel. Default: {DEFAULT_SHEET}",
    )
    parser.add_argument(
        "--mode",
        choices=["choropleth-cyber", "cyber", "standar"],
        default="cyber",
        help="Mode tampilan. Default: cyber",
    )
    parser.add_argument(
        "--tahun",
        type=int,
        choices=[1, 2],
        default=1,
        help="Tahun rekap bo.json (mode choropleth-cyber). Default: 1",
    )
    parser.add_argument(
        "--metric",
        choices=["kebakaran", "luas", "kerugian"],
        default="kebakaran",
        help="Indikator thermal (mode choropleth-cyber). Default: kebakaran",
    )
    parser.add_argument(
        "--warna",
        choices=["confidence", "seragam"],
        default="confidence",
        help="Warna titik mode standar. Default: confidence",
    )
    parser.add_argument(
        "--ukuran-titik",
        type=float,
        default=8.0,
        help="Ukuran titik. Default: 8",
    )
    parser.add_argument(
        "--thermal",
        choices=["glow", "overlay", "both", "off"],
        default="both",
        help="Efek thermal mode cyber. Default: both",
    )
    parser.add_argument("--auto-rotate", action="store_true", default=True)
    parser.add_argument("--no-auto-rotate", dest="auto_rotate", action="store_false")
    parser.add_argument("--ticker", action="store_true", default=True)
    parser.add_argument("--no-ticker", dest="ticker", action="store_false")
    parser.add_argument("--plot3d", action="store_true", default=True,
                        help="Tampilkan juga plot 3D matplotlib (default: ya)")
    parser.add_argument("--no-plot3d", dest="plot3d", action="store_false")
    parser.add_argument("--co", action="store_true", default=True,
                        help="Tampilkan peta CO NASA AIRS 500 hPa (butuh internet)")
    parser.add_argument("--no-co", dest="co", action="store_false")
    parser.add_argument("--tanggal-co", default=None, metavar="YYYY-MM-DD",
                        help="Tanggal akhir komposit 3 hari CO. Default: kemarin")
    parser.add_argument("--glow-intensitas", type=float, default=1.0)
    parser.add_argument(
        "--screenshot",
        default=None,
        metavar="FILE.png",
        help="Simpan hasil render ke PNG tanpa membuka jendela.",
    )
    parser.add_argument("--judul", default=None)
    parser.add_argument("--lebar", type=int, default=1500)
    parser.add_argument("--tinggi", type=int, default=950)
    return parser.parse_args()


def _jalankan_plot3d(args: argparse.Namespace) -> mp.Process | None:
    """Jalankan plot matplotlib di proses terpisah supaya muncul bersamaan
    dengan jendela globe (keduanya tidak saling menunggu)."""
    if not args.plot3d:
        return None
    if args.screenshot:
        simpan = str(Path(args.screenshot).with_name(Path(args.screenshot).stem + "_plot3d.png"))
        buat_plot_3d(args.file, args.sheet, simpan=simpan, tampilkan=False)
        return None
    proses = mp.Process(target=buat_plot_3d, args=(args.file, args.sheet), name="plot3d")
    proses.start()
    return proses


def _jalankan_co(args: argparse.Namespace) -> mp.Process | None:
    if not args.co:
        return None
    if args.screenshot:
        simpan = str(Path(args.screenshot).with_name(Path(args.screenshot).stem + "_co.png"))
        buat_peta_co(args.file, args.sheet, args.tanggal_co, simpan=simpan, tampilkan=False)
        return None
    proses = mp.Process(target=buat_peta_co, args=(args.file, args.sheet, args.tanggal_co), name="co")
    proses.start()
    return proses


def main() -> int:
    args = _argumen()
    path = Path(args.file)

    if args.mode == "choropleth-cyber":
        try:
            rekap = load_rekap_bo()
            df_tahun = rekap[args.tahun - 1]
        except Exception as err:
            print(f"[ERROR] {err}", file=sys.stderr)
            return 1
        print(f"Mode   : choropleth-cyber | Tahun: {args.tahun} | Metric: {args.metric}")
        print(f"Jumlah wilayah: {len(df_tahun)}")
        buat_choropleth_cyber(
            df_tahun,
            metric=args.metric,
            ukuran_jendela=(args.lebar, args.tinggi),
            screenshot=args.screenshot,
            tampilkan=args.screenshot is None,
        )
        return 0

    try:
        data = load_hotspots(path, args.sheet)
    except (FileNotFoundError, KeyError, ValueError) as err:
        print(f"[ERROR] {err}", file=sys.stderr)
        return 1

    if data.empty:
        print("[ERROR] Tidak ada baris dengan koordinat yang valid.", file=sys.stderr)
        return 1

    print(f"File   : {path.name} (sheet {args.sheet!r})")
    print(ringkasan(data))
    print()
    print(f"Mode   : {args.mode} | Thermal: {args.thermal} | AutoRotate: {args.auto_rotate} | Ticker: {args.ticker}")

    proses_plot = _jalankan_plot3d(args)
    proses_co = _jalankan_co(args)

    try:
        if args.mode == "cyber":
            buat_globe_cyber(
                data,
                ukuran_titik=args.ukuran_titik,
                ukuran_jendela=(args.lebar, args.tinggi),
                screenshot=args.screenshot,
                tampilkan=args.screenshot is None,
                thermal=args.thermal,
                auto_rotate=args.auto_rotate,
                ticker=args.ticker,
                glow_intensitas=args.glow_intensitas,
            )
        else:
            buat_globe(
                data,
                warna=args.warna,
                ukuran_titik=max(5.0, args.ukuran_titik - 1.0),
                ukuran_jendela=(args.lebar, args.tinggi),
                judul=args.judul,
                screenshot=args.screenshot,
                tampilkan=args.screenshot is None,
            )
    finally:
        # Tunggu jendela plot 3D / peta CO ditutup (kalau masih terbuka).
        for proses in (proses_plot, proses_co):
            if proses is not None:
                proses.join()
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    raise SystemExit(main())