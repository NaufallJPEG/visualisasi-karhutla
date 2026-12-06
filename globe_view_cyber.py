"""Globe 3D sebaran titik panas (hotspot) karhutla.

Tampilan mengikuti gaya "Feeling Globe" (Scott Murray / WebGL Globe):
- latar hitam, globe biru gelap yang berputar pelan
- batang (spike) cahaya dari permukaan globe, tinggi = kepadatan hotspot
- panel tipografi di kiri (judul, filter, catatan) dan kredit di kanan bawah
"""

from __future__ import annotations

import math
import textwrap
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pyvista as pv
import vtk
from PIL import Image

from data_loader import judul_tanggal

BASE = Path(__file__).resolve().parent
ASSETS = BASE / "assets"
TEKSTUR = ASSETS / "earth-blue-marble.jpg"
TEKSTUR_NAVY = ASSETS / "earth-blue-marble-navy.png"
TEKSTUR_URL = "https://unpkg.com/three-globe/example/img/earth-blue-marble.jpg"

RADIUS_BUMI = 1.0
RADIUS_TITIK = 1.0
TINGGI_SPIKE_MAKS = 0.34
UKURAN_SEL = 0.4

WARNA_KATEGORI = {
    "Low": "#ffd166",
    "Medium": "#ff9f1c",
    "High": "#ff3b30",
}


def latlon_ke_xyz(lat, lon, radius: float = RADIUS_BUMI) -> np.ndarray:
    lat = np.radians(np.asarray(lat, dtype=float))
    lon = np.radians(np.asarray(lon, dtype=float))
    x = radius * np.cos(lat) * np.cos(lon)
    y = radius * np.cos(lat) * np.sin(lon)
    z = radius * np.sin(lat)
    return np.column_stack([x, y, z])


def _siapkan_tekstur(path: Path = TEKSTUR) -> Path | None:
    if not path.exists():
        ASSETS.mkdir(parents=True, exist_ok=True)
        try:
            print(f"Mengunduh tekstur Bumi ({TEKSTUR_URL}) ...")
            with urllib.request.urlopen(TEKSTUR_URL, timeout=60) as resp:
                path.write_bytes(resp.read())
            print(f"Tekstur disimpan di {path.relative_to(BASE)}")
        except Exception as err:
            print(f"Gagal mengunduh tekstur ({err}).")
            return None

    if TEKSTUR_NAVY.exists():
        return TEKSTUR_NAVY

    try:
        img = Image.open(path).convert("RGB")
        arr = np.asarray(img).astype(np.float32) / 255.0
        lum = arr @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        lum = np.clip((lum - 0.02) * 1.25, 0.0, 1.0)
        tint = np.array([0.34, 0.52, 0.95], dtype=np.float32)
        rgb = lum[..., None] * tint * 0.42
        rgb = rgb + np.array([0.004, 0.012, 0.035], dtype=np.float32)
        rgb = np.clip(rgb, 0.0, 1.0)
        Image.fromarray((rgb * 255).astype(np.uint8)).save(TEKSTUR_NAVY)
        return TEKSTUR_NAVY
    except Exception as err:
        print(f"Gagal menyiapkan tekstur navy ({err}).")
        return path


def buat_bola_bumi(resolusi_bujur: int = 360, resolusi_lintang: int = 180) -> pv.PolyData:
    bujur = np.linspace(-180, 180, resolusi_bujur + 1)
    lintang = np.linspace(-90, 90, resolusi_lintang + 1)
    grid_bujur, grid_lintang = np.meshgrid(bujur, lintang)
    lat = np.radians(grid_lintang)
    lon = np.radians(grid_bujur)
    x = (np.cos(lat) * np.cos(lon)).ravel()
    y = (np.cos(lat) * np.sin(lon)).ravel()
    z = np.sin(lat).ravel()
    bola = pv.StructuredGrid()
    bola.points = np.column_stack([x, y, z])
    bola.dimensions = (resolusi_bujur + 1, resolusi_lintang + 1, 1)
    bola.active_texture_coordinates = np.column_stack(
        [((grid_bujur + 180) / 360).ravel(), ((grid_lintang + 90) / 180).ravel()]
    )
    return bola.extract_surface(algorithm="dataset_surface").compute_normals(
        auto_orient_normals=True
    )


def _panel(
    plotter: pv.Plotter,
    teks: str,
    x: float,
    y: float,
    ukuran: int = 13,
    warna: tuple[float, float, float] = (1.0, 1.0, 1.0),
    opasitas: float = 1.0,
    latar: tuple[float, float, float] | None = None,
    opasitas_latar: float = 0.0,
    serif: bool = True,
    tebal: bool = False,
    rata: str = "left",
    vertikal: str = "top",
):
    """Teks 2D dengan latar semi-transparan, seperti panel HTML."""
    aktor = vtk.vtkTextActor()
    aktor.SetInput(teks)
    properti = aktor.GetTextProperty()
    properti.SetFontSize(ukuran)
    properti.SetColor(*warna)
    properti.SetOpacity(opasitas)
    if serif:
        properti.SetFontFamilyToTimes()
    else:
        properti.SetFontFamilyToArial()
    properti.SetBold(tebal)
    properti.SetLineSpacing(1.15)
    if latar is not None:
        properti.SetBackgroundColor(*latar)
        properti.SetBackgroundOpacity(opasitas_latar)
    if rata == "center":
        properti.SetJustificationToCentered()
    elif rata == "right":
        properti.SetJustificationToRight()
    else:
        properti.SetJustificationToLeft()
    if vertikal == "bottom":
        properti.SetVerticalJustificationToBottom()
    elif vertikal == "center":
        properti.SetVerticalJustificationToCentered()
    else:
        properti.SetVerticalJustificationToTop()
    koord = aktor.GetPositionCoordinate()
    koord.SetCoordinateSystemToNormalizedViewport()
    koord.SetValue(float(x), float(y))
    plotter.add_actor(aktor)
    return aktor


def _rapikan(teks: str, lebar: int = 42) -> str:
    baris: list[str] = []
    for paragraf in teks.split("\n\n"):
        for potong in textwrap.wrap(paragraf, width=lebar):
            baris.append("  " + potong)
        baris.append("")
    return "\n".join(b.ljust(lebar + 4) for b in baris).rstrip()


def _agregasi_sel(df: pd.DataFrame, ukuran_sel: float = UKURAN_SEL) -> pd.DataFrame:
    lat_bin = np.floor((df["lat"].values + 90.0) / ukuran_sel).astype(np.int64)
    lon_bin = np.floor((df["lon"].values + 180.0) / ukuran_sel).astype(np.int64)
    kunci = lat_bin * 100000 + lon_bin

    kerja = pd.DataFrame(
        {
            "kunci": kunci,
            "lat": df["lat"].values,
            "lon": df["lon"].values,
            "confidence": df["confidence"].astype(str).values,
        }
    )
    sel = kerja.groupby("kunci").agg(
        lat=("lat", "mean"),
        lon=("lon", "mean"),
        jumlah=("lat", "size"),
    )
    dominan = kerja.groupby("kunci")["confidence"].agg(
        lambda s: s.value_counts().idxmax()
    )
    sel["kategori"] = dominan.reindex(sel.index)
    return sel.reset_index(drop=True)


def _buat_spike(sel: pd.DataFrame, jumlah_maks: float):
    if sel.empty or jumlah_maks <= 0:
        return None, None, None
    fraksi = sel["jumlah"].values.astype(float) / jumlah_maks
    tinggi = 0.03 + TINGGI_SPIKE_MAKS * np.power(fraksi, 0.55)
    dasar = latlon_ke_xyz(sel["lat"].values, sel["lon"].values, RADIUS_TITIK)
    puncak = latlon_ke_xyz(sel["lat"].values, sel["lon"].values, RADIUS_TITIK + tinggi)
    titik = np.vstack([dasar, puncak])

    n = len(sel)
    garis = np.empty(n * 3, dtype=np.int64)
    idx = np.arange(n, dtype=np.int64)
    garis[0::3] = 2
    garis[1::3] = idx * 2
    garis[2::3] = idx * 2 + 1
    mesh = pv.PolyData(titik, lines=garis)
    return mesh, dasar, puncak


def buat_globe_cyber(
    df: pd.DataFrame,
    ukuran_titik: float = 8.0,
    ukuran_jendela: tuple[int, int] = (1500, 950),
    screenshot: str | Path | None = None,
    tampilkan: bool = True,
    thermal: str = "both",
    auto_rotate: bool = True,
    ticker: bool = True,
    glow_intensitas: float = 1.0,
):
    off_screen = not tampilkan or screenshot is not None
    lebar, tinggi = ukuran_jendela
    plotter = pv.Plotter(off_screen=off_screen, window_size=ukuran_jendela)
    plotter.set_background("#000000")
    try:
        plotter.enable_anti_aliasing()
    except Exception:
        pass

    # ---------- globe ----------
    bumi = buat_bola_bumi()
    path_tex = _siapkan_tekstur()
    if path_tex is not None:
        tex = pv.read_texture(str(path_tex))
        plotter.add_mesh(
            bumi,
            texture=tex,
            smooth_shading=True,
            specular=0.05,
            diffuse=0.55,
            ambient=0.55,
            pickable=False,
            name="bumi",
        )
    else:
        plotter.add_mesh(
            bumi,
            color="#0b1c33",
            smooth_shading=True,
            specular=0.1,
            ambient=0.5,
            pickable=False,
            name="bumi",
        )

    # halo atmosfer tipis
    halo = pv.Sphere(radius=1.055, theta_resolution=96, phi_resolution=96)
    aktor_halo = plotter.add_mesh(
        halo,
        color="#2f6fb5",
        opacity=0.055,
        lighting=False,
        pickable=False,
        name="halo",
    )
    try:
        aktor_halo.GetProperty().SetBlendingModeToAdditive()
    except Exception:
        pass

    # ---------- spike per kategori confidence ----------
    sel = _agregasi_sel(df)
    jumlah_maks = float(sel["jumlah"].max()) if len(sel) else 0.0
    grup: dict[str, list] = {}
    data_animasi: list[dict] = []

    for kategori in ("Low", "Medium", "High"):
        bagian = sel[sel["kategori"] == kategori]
        mesh, dasar, puncak = _buat_spike(bagian, jumlah_maks)
        if mesh is None:
            continue
        warna = WARNA_KATEGORI[kategori]
        aktor = plotter.add_mesh(
            mesh,
            color=warna,
            render_lines_as_tubes=True,
            line_width=2.4,
            lighting=False,
            pickable=False,
            name=f"spike_{kategori}",
        )
        mesh_glow = mesh.copy()
        aktor_glow = plotter.add_mesh(
            mesh_glow,
            color=warna,
            render_lines_as_tubes=True,
            line_width=7.0,
            opacity=0.10 * glow_intensitas,
            lighting=False,
            pickable=False,
            name=f"glow_{kategori}",
        )
        puncak_mesh = pv.PolyData(puncak)
        aktor_puncak = plotter.add_mesh(
            puncak_mesh,
            color=warna,
            render_points_as_spheres=True,
            point_size=4.0,
            opacity=0.9,
            lighting=False,
            pickable=False,
            name=f"tip_{kategori}",
        )
        grup[kategori] = [aktor, aktor_glow, aktor_puncak]
        data_animasi.append(
            {
                "kategori": kategori,
                "dasar": dasar,
                "puncak": puncak,
                "mesh": mesh,
                "mesh_glow": mesh_glow,
                "puncak_mesh": puncak_mesh,
                "fase": len(data_animasi) * 0.7,
            }
        )

    # ---------- kamera ----------
    arah = latlon_ke_xyz(-2.0, 117.0, 1.0)[0]
    kamera = plotter.camera
    kamera.up = (0.0, 0.0, 1.0)
    kamera.position = tuple(arah * 4.2)
    kamera.focal_point = (0.0, 0.0, 0.0)
    kamera.view_angle = 32.0

    # ---------- panel UI ----------
    margin_x = 20.0 / lebar
    judul = f"  Titik Panas Karhutla, {judul_tanggal(df)}  "
    _panel(
        plotter,
        judul,
        margin_x,
        1.0 - 20.0 / tinggi,
        ukuran=16,
        latar=(0.0, 0.0, 0.0),
        opasitas_latar=0.2,
        serif=True,
    )

    # baris filter
    item_filter = [("Semua", None), ("Low", "Low"), ("Medium", "Medium"), ("High", "High")]
    aktor_filter = []
    kotak_filter = []
    y_filter = 1.0 - 64.0 / tinggi
    for i, (label, kunci) in enumerate(item_filter):
        x_px = 20.0 + i * 92.0 + 46.0
        aktor = _panel(
            plotter,
            label,
            x_px / lebar,
            y_filter,
            ukuran=15,
            warna=(0.62, 0.62, 0.62),
            serif=True,
            rata="center",
        )
        aktor_filter.append(aktor)
        kotak_filter.append(
            (kunci, 20.0 + i * 92.0, 20.0 + (i + 1) * 92.0, tinggi - 92.0, tinggi - 52.0)
        )

    jumlah = len(df)
    provinsi = df["provinsi"].nunique() if "provinsi" in df else 0
    teks_catatan = _rapikan(
        "Globe ini memetakan sebaran titik panas (hotspot) karhutla di "
        f"Indonesia pada {judul_tanggal(df)}. Setiap batang mewakili satu sel "
        "area; tinggi batang menunjukkan kepadatan relatif titik panas, "
        "sedangkan warnanya menunjukkan tingkat confidence yang dominan.\n\n"
        f"Data mencakup {jumlah:,} titik dari {provinsi} provinsi. Sebagian "
        "besar titik terkonsentrasi di Kalimantan dan Sumatera.\n\n"
        "Klik kategori di atas untuk memfilter batang menurut confidence.\n\n"
        "Sumber: sebaran-hotspot.xlsx (sheet Detail). Visualisasi: PyVista / VTK.".replace(
            ",", "."
        )
    )
    _panel(
        plotter,
        teks_catatan,
        margin_x,
        1.0 - 190.0 / tinggi,
        ukuran=12,
        warna=(0.62, 0.62, 0.62),
        latar=(0.0, 0.0, 0.0),
        opasitas_latar=0.2,
        serif=True,
    )

    teks_kredit = (
        "  Sebaran Titik Panas Karhutla  \u2022  "
        f"{judul_tanggal(df)}  \u2022  {jumlah:,} titik  \u2022  "
        "Sumber: sebaran-hotspot.xlsx (Detail)  ".replace(",", ".")
    )
    aktor_kredit = _panel(
        plotter,
        teks_kredit,
        1.0 - 12.0 / lebar,
        10.0 / tinggi,
        ukuran=10,
        warna=(0.85, 0.85, 0.85),
        latar=(0.0, 0.0, 0.0),
        opasitas_latar=0.8,
        serif=False,
        rata="right",
        vertikal="bottom",
    )

    _panel(
        plotter,
        "\n  INDONESIA  \n  FIRE HOTSPOT  \n",
        margin_x,
        14.0 / tinggi,
        ukuran=11,
        warna=(0.80, 0.88, 1.0),
        latar=(0.0, 0.0, 0.0),
        opasitas_latar=0.85,
        serif=True,
        tebal=True,
        vertikal="bottom",
    )

    # ---------- interaksi filter ----------
    if not off_screen:
        keadaan = {"aktif": None}

        def _terapkan_filter(kunci):
            keadaan["aktif"] = kunci
            for nama, aktor_list in grup.items():
                tampil = kunci is None or nama == kunci
                for aktor in aktor_list:
                    aktor.SetVisibility(tampil)
            for (label, k), aktor in zip(item_filter, aktor_filter):
                aktif = k == kunci
                properti = aktor.GetTextProperty()
                if aktif:
                    properti.SetColor(1.0, 1.0, 1.0)
                    properti.SetOpacity(1.0)
                else:
                    properti.SetColor(0.62, 0.62, 0.62)
                    properti.SetOpacity(0.9)
            if kunci is None:
                teks = (
                    "  Sebaran Titik Panas Karhutla  \u2022  "
                    f"{judul_tanggal(df)}  \u2022  {jumlah:,} titik  \u2022  "
                    "Sumber: sebaran-hotspot.xlsx (Detail)  ".replace(",", ".")
                )
            else:
                n_kat = int((df["confidence"].astype(str) == kunci).sum())
                teks = (
                    f"  Filter: {kunci}  \u2022  {n_kat:,} titik  \u2022  "
                    f"{judul_tanggal(df)}  \u2022  Klik 'Semua' untuk kembali  ".replace(
                        ",", "."
                    )
                )
            aktor_kredit.SetInput(teks)
            plotter.render()

        def _klik(obj, event):
            try:
                x, y = plotter.iren.interactor.GetEventPosition()
            except Exception:
                return
            for kunci, x0, x1, y0, y1 in kotak_filter:
                if x0 <= x <= x1 and y0 <= y <= y1:
                    _terapkan_filter(kunci)
                    return

        plotter.iren.interactor.AddObserver("LeftButtonPressEvent", _klik)
        _terapkan_filter(None)

        # ---------- animasi ----------
        def _update():
            try:
                if auto_rotate:
                    plotter.camera.azimuth(0.07)
            except Exception:
                pass

            waktu = time.time()
            for item in data_animasi:
                denyut = 0.86 + 0.14 * (
                    0.5 + 0.5 * math.sin(waktu * 1.15 + item["fase"])
                )
                dasar = item["dasar"]
                puncak = item["puncak"]
                titik = np.vstack([dasar, dasar + (puncak - dasar) * denyut])
                item["mesh"].points = titik
                item["mesh_glow"].points = titik
                item["puncak_mesh"].points = dasar + (puncak - dasar) * denyut
            plotter.render()

        plotter.iren.add_timer_event(max_steps=None, duration=40, callback=_update)

    if screenshot is not None:
        screenshot = Path(screenshot)
        screenshot.parent.mkdir(parents=True, exist_ok=True)
        plotter.show(screenshot=str(screenshot), auto_close=True)
        print(f"Screenshot disimpan: {screenshot}")
    elif tampilkan:
        plotter.show(title="Titik Panas Karhutla")

    return plotter
