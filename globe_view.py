"""Globe 3D interaktif untuk sebaran titik panas (hotspot) karhutla.

Memakai pyvista/VTK: bola Bumi bertekstur, titik hotspot menempel di
permukaannya, dan klik pada titik menampilkan detail di sudut jendela.
"""

from __future__ import annotations

import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import pyvista as pv

from data_loader import judul_tanggal

BASE = Path(__file__).resolve().parent
ASSETS = BASE / "assets"
TEKSTUR = ASSETS / "earth-blue-marble.jpg"
TEKSTUR_URL = "https://unpkg.com/three-globe/example/img/earth-blue-marble.jpg"

# Warna titik per tingkat confidence
WARNA_CONFIDENCE = {
    "Low": "#ffd166",
    "Medium": "#ff8c42",
    "High": "#ff2d2d",
}
WARNA_SERAGAM = "#ff5a1f"

RADIUS_BUMI = 1.0
RADIUS_TITIK = 1.004  # sedikit di atas permukaan agar tidak tertelan tekstur

RESOLUSI_BUJUR = 360  # segmen keliling globe
RESOLUSI_LINTANG = 180


# ---------------------------------------------------------------------------
# utilitas
# ---------------------------------------------------------------------------
def latlon_ke_xyz(lat, lon, radius: float = RADIUS_BUMI) -> np.ndarray:
    """Konversi lintang/bujur (derajat) menjadi koordinat kartesian 3D."""
    lat = np.radians(np.asarray(lat, dtype=float))
    lon = np.radians(np.asarray(lon, dtype=float))
    x = radius * np.cos(lat) * np.cos(lon)
    y = radius * np.cos(lat) * np.sin(lon)
    z = radius * np.sin(lat)
    return np.column_stack([x, y, z])


def buat_bola_bumi(
    resolusi_bujur: int = RESOLUSI_BUJUR,
    resolusi_lintang: int = RESOLUSI_LINTANG,
) -> pv.PolyData:
    """Bola Bumi dengan koordinat tekstur equirectangular yang tepat.

    Dibuat manual (bukan pv.Sphere) supaya UV tekstur persis mengikuti
    rumus u=(lon+180)/360 dan v=(lat+90)/180, tanpa pergeseran/seam.
    """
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
        [
            ((grid_bujur + 180) / 360).ravel(),
            ((grid_lintang + 90) / 180).ravel(),
        ]
    )

    permukaan = bola.extract_surface(algorithm="dataset_surface")
    return permukaan.compute_normals(auto_orient_normals=True)



def _warna_rgb(hex_warna: str) -> tuple[float, float, float]:
    h = hex_warna.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))


def _siapkan_tekstur(path: Path = TEKSTUR) -> Path | None:
    """Unduh tekstur Bumi sekali, lalu simpan di folder assets/."""
    if path.exists():
        return path

    ASSETS.mkdir(parents=True, exist_ok=True)
    try:
        print(f"Mengunduh tekstur Bumi ({TEKSTUR_URL}) ...")
        with urllib.request.urlopen(TEKSTUR_URL, timeout=60) as resp:
            path.write_bytes(resp.read())
        print(f"Tekstur disimpan di {path.relative_to(BASE)}")
    except Exception as err:  # offline / URL berubah
        print(f"Gagal mengunduh tekstur ({err}). Memakai bola tanpa tekstur.")
        return None

    return path


def _teks_info(baris: pd.Series) -> str:
    """Susun teks detail satu titik hotspot."""
    koordinat = f"{baris['lat']:.5f}, {baris['lon']:.5f}"

    def nilai(kolom: str) -> str:
        v = baris.get(kolom)
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return "-"
        return str(v)

    baris_teks = [
        ("Provinsi", nilai("provinsi")),
        ("Kab/Kota", nilai("kab_kota")),
        ("Kecamatan", nilai("kecamatan")),
        ("Desa", nilai("desa")),
        ("Tanggal", nilai("tanggal_teks")),
        ("Waktu", nilai("waktu")),
        ("Satelit", nilai("satelit")),
        ("Confidence", nilai("confidence")),
        ("Koordinat", koordinat),
    ]
    lebar = max(len(label) for label, _ in baris_teks)
    return "\n".join(f"{label.ljust(lebar)} : {isi}" for label, isi in baris_teks)


# ---------------------------------------------------------------------------
# globe
# ---------------------------------------------------------------------------
def buat_globe(
    df: pd.DataFrame,
    warna: str = "confidence",
    ukuran_titik: float = 7.0,
    ukuran_jendela: tuple[int, int] = (1400, 900),
    judul: str | None = None,
    screenshot: str | Path | None = None,
    tampilkan: bool = True,
) -> pv.Plotter:
    """Bangun globe 3D dari dataframe hotspot dan tampilkan jendelanya.

    Args:
        df: dataframe hasil data_loader.load_hotspots().
        warna: "confidence" (warna per tingkat keyakinan) atau "seragam".
        ukuran_titik: ukuran titik dalam piksel.
        ukuran_jendela: (lebar, tinggi) jendela dalam piksel.
        judul: judul kustom; default dibuat otomatis dari isi data.
        screenshot: kalau diisi, render off-screen dan simpan ke PNG.
        tampilkan: False untuk mode screenshot (tanpa membuka jendela).
    """
    off_screen = not tampilkan or screenshot is not None
    plotter = pv.Plotter(off_screen=off_screen, window_size=ukuran_jendela)
    plotter.set_background("#060a13")

    # --- bola Bumi ------------------------------------------------------
    bumi = buat_bola_bumi()

    path_tekstur = _siapkan_tekstur()
    if path_tekstur is not None:
        tekstur = pv.read_texture(str(path_tekstur))
        plotter.add_mesh(
            bumi,
            texture=tekstur,
            smooth_shading=True,
            specular=0.15,
            diffuse=0.95,
            ambient=0.35,
            pickable=False,
        )
    else:
        plotter.add_mesh(
            bumi,
            color="#1b3b63",
            smooth_shading=True,
            specular=0.2,
            diffuse=0.9,
            ambient=0.3,
            pickable=False,
        )

    # --- titik hotspot --------------------------------------------------
    xyz = latlon_ke_xyz(df["lat"].values, df["lon"].values, RADIUS_TITIK)
    titik = pv.PolyData(xyz)

    if warna == "seragam" or "confidence" not in df:
        rgb = np.tile(_warna_rgb(WARNA_SERAGAM), (len(df), 1))
        legenda = [["Titik panas", WARNA_SERAGAM]]
    else:
        kunci = df["confidence"].astype(str).fillna("Low").values
        rgb = np.array(
            [_warna_rgb(WARNA_CONFIDENCE.get(k, WARNA_SERAGAM)) for k in kunci]
        )
        legenda = [
            ["High", WARNA_CONFIDENCE["High"]],
            ["Medium", WARNA_CONFIDENCE["Medium"]],
            ["Low", WARNA_CONFIDENCE["Low"]],
        ]

    titik["warna"] = rgb
    plotter.add_mesh(
        titik,
        scalars="warna",
        rgb=True,
        render_points_as_spheres=True,
        point_size=ukuran_titik,
        name="hotspot",
    )

    # --- teks & legenda -------------------------------------------------
    if judul is None:
        judul = (
            f"Sebaran Titik Panas Karhua \u2014 {judul_tanggal(df)}\n"
            f"{len(df):,} titik hotspot".replace(",", ".")
        )

    plotter.add_text(
        judul,
        position="upper_edge",
        font_size=13,
        color="#f2f6ff",
        name="judul",
        shadow=True,
    )
    plotter.add_legend(
        legenda,
        bcolor="#0b1220",
        border=True,
        size=(0.14, 0.12),
        loc="lower right",
    )
    plotter.add_text(
        "Sumber: sebaran-hotspot.xlsx \u00b7 Sheet Detail",
        position=(10, 10),
        font_size=8,
        color="#8ea1c4",
        name="sumber",
    )

    # --- panel info klik ------------------------------------------------
    petunjuk = "Klik salah satu titik hotspot\nuntuk melihat detailnya."
    plotter.add_text(
        petunjuk,
        position="upper_left",
        font_size=10,
        color="#cdd9ef",
        font="courier",
        name="info",
    )

    # --- kamera menghadap Indonesia ------------------------------------
    arah = latlon_ke_xyz(-2.0, 117.0, 1.0)[0]
    plotter.camera.up = (0.0, 0.0, 1.0)
    plotter.camera.position = tuple(arah * 3.05)
    plotter.camera.focal_point = (0.0, 0.0, 0.0)
    plotter.camera.view_angle = 32.0
    plotter.camera_set = True

    # --- interaksi klik --------------------------------------------------
    if not off_screen:
        daftar_xyz = xyz
        indeks = np.arange(len(df))

        def saat_klik(*args) -> None:
            posisi = None
            for arg in args:
                kandidat = np.asarray(arg, dtype=float) if arg is not None else None
                if kandidat is not None and kandidat.shape == (3,):
                    posisi = kandidat
                    break
            if posisi is None:
                return

            jarak = np.linalg.norm(daftar_xyz - posisi, axis=1)
            i = int(np.argmin(jarak))
            if jarak[i] > 0.05:  # klik terlalu jauh dari titik mana pun
                return

            baris = df.iloc[i]
            warna_titik = rgb[i]
            plotter.add_text(
                _teks_info(baris),
                position="upper_left",
                font_size=10,
                color="#ffffff",
                font="courier",
                name="info",
                render=False,
            )

            # penanda titik terpilih
            plotter.remove_actor("penanda")
            penanda = pv.Sphere(
                radius=0.014, center=tuple(daftar_xyz[i]), theta_resolution=24,
                phi_resolution=24,
            )
            plotter.add_mesh(
                penanda,
                color="#00e5ff",
                emissive=True,
                name="penanda",
            )
            plotter.render()

        plotter.enable_point_picking(
            callback=saat_klik,
            use_picker=True,
            left_clicking=True,
            show_message=False,
            show_point=False,
            tolerance=0.02,
        )

    if screenshot is not None:
        screenshot = Path(screenshot)
        screenshot.parent.mkdir(parents=True, exist_ok=True)
        plotter.show(screenshot=str(screenshot), auto_close=True)
        print(f"Screenshot disimpan: {screenshot}")
    elif tampilkan:
        plotter.show(title="Sebaran Titik Panas Karhutla")

    return plotter
