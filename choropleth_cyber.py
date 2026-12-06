"""Choropleth 3D Cyber-Thermal Rekap Kebakaran Jawa Barat (Flat Map)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyvista as pv

BASE = Path(__file__).resolve().parent
ASSETS = BASE / "assets"
GEO = ASSETS / "jabar_kabkota.geojson"


def _thermal_cmap(t):
    t = np.clip(t, 0.0, 1.0)
    r = np.clip(2.5 * t - 0.5, 0, 1)
    g = np.clip(2.0 * t, 0, 1)
    g = np.where(t > 0.5, np.clip(2.0 - 2.0 * (t - 0.5), 0, 1), g)
    b = np.clip(1.0 - 3.0 * t, 0, 1)
    b = np.where(t < 0.3, np.clip(1.0 - t * 2.0, 0, 1), b)
    return np.column_stack([r, g, b])


def _norm_name(s):
    return str(s).strip().upper().replace("KABUPATEN ", "").replace("KOTA ", "")


def buat_choropleth_cyber(
    df_tahun: pd.DataFrame,
    metric: str = "kebakaran",
    ukuran_jendela: tuple[int, int] = (1600, 1000),
    screenshot: str | Path | None = None,
    tampilkan: bool = True,
):
    off_screen = not tampilkan or screenshot is not None
    plotter = pv.Plotter(off_screen=off_screen, window_size=ukuran_jendela)
    plotter.set_background("#000510")

    gj = json.loads(GEO.read_text(encoding="utf-8"))
    df = df_tahun.copy()
    df["nama_norm"] = df["nama"].astype(str).str.strip().str.upper()
    df["nama_norm2"] = df["nama"].apply(_norm_name)

    if metric == "luas":
        vals = df["luas"].astype(float)
        label_m = "LUAS TERBAKAR (HA)"
    elif metric == "kerugian":
        vals = df["kerugian"].astype(float)
        label_m = "JUMLAH KERUGIAN (RP)"
    else:
        vals = df["kebakaran"].astype(float)
        label_m = "JUMLAH KEBAKARAN"

    vmin, vmax = float(vals.min()), float(vals.max())
    if vmax - vmin < 1e-9:
        vmax = vmin + 1.0

    total_keb = int(df["kebakaran"].sum())
    total_luas = float(df["luas"].sum())
    total_rug = float(df["kerugian"].sum())

    meshes = []
    names = []
    data_row = []

    # focus area Jawa Barat
    cx, cy = 108.0, -7.0
    scale = 85.0

    for feat in gj["features"]:
        props = feat["properties"]
        nama = props.get("nama") or props.get("NAMOBJ") or props.get("WADMKK") or ""
        nama_n = str(nama).strip().upper()
        nama_n2 = _norm_name(nama_n)

        row = None
        for _, r in df.iterrows():
            if r["nama_norm"] == nama_n or r["nama_norm2"] == nama_n2 or r["nama_norm2"] in nama_n2 or nama_n2 in r["nama_norm2"]:
                row = r
                break
        if row is None:
            continue

        geom = feat["geometry"]
        if geom["type"] == "Polygon":
            rings = geom["coordinates"]
        elif geom["type"] == "MultiPolygon":
            rings = geom["coordinates"][0]
        else:
            continue

        idx_df = df.index[df["nama_norm"] == row["nama_norm"]]
        if len(idx_df) == 0:
            continue
        val_row = float(vals[idx_df[0]])
        t = (val_row - vmin) / (vmax - vmin) if (vmax - vmin) > 1e-12 else 0.0
        h = 0.8 + t * 2.6
        rgb_arr = _thermal_cmap(t)
        rgb = (float(rgb_arr[0, 0]), float(rgb_arr[0, 1]), float(rgb_arr[0, 2]))

        ring = rings[0]
        lonlat = np.array(ring)
        x = (lonlat[:, 0] - cx) * scale
        y = (lonlat[:, 1] - cy) * scale
        z0 = np.zeros(len(x))
        z1 = np.ones(len(x)) * h
        pts = []
        faces = []
        pidx = 0
        n = len(x)
        for i in range(n - 1):
            a = pidx; b = pidx + 1; c = pidx + 3; d = pidx + 2
            pts.extend([(x[i], y[i], z0[i]), (x[i + 1], y[i + 1], z0[i + 1]), (x[i], y[i], z1[i]), (x[i + 1], y[i + 1], z1[i + 1])])
            faces.extend([4, a, b, c, d])
            pidx += 4
        base = pidx
        for i in range(n):
            pts.append((x[i], y[i], z1[i]))
        for i in range(1, n - 1):
            faces.extend([3, base, base + i, base + i + 1])
        poly = pv.PolyData(pts, faces)
        poly = poly.compute_normals()
        plotter.add_mesh(poly, color=rgb, smooth_shading=True, specular=0.4, ambient=0.5, emissive=True, show_edges=False, name=f"reg_{nama_n}")
        meshes.append(f"reg_{nama_n}")
        names.append(str(row["nama"]))
        data_row.append(row)

        # border
        border = pv.Line((x[0], y[0], z1[0]), (x[-1], y[-1], z1[-1]))
        bpts = []
        for i in range(n):
            bpts.append((x[i], y[i], z1[i]))
        line = pv.Spline(np.array(bpts), n * 2)
        plotter.add_mesh(line.tube(radius=0.03), color="#00e5ff", opacity=0.6, lighting=False, pickable=False)

    # grid
    for gx in np.linspace(-400, 400, 17):
        pts = np.column_stack([np.full(40, gx), np.linspace(-400, 400, 40), np.zeros(40)])
        ln = pv.Spline(pts, 80)
        plotter.add_mesh(ln.tube(radius=0.015), color="#00e5ff", opacity=0.08, lighting=False, pickable=False)
    for gy in np.linspace(-400, 400, 17):
        pts = np.column_stack([np.linspace(-400, 400, 40), np.full(40, gy), np.zeros(40)])
        ln = pv.Spline(pts, 80)
        plotter.add_mesh(ln.tube(radius=0.015), color="#00e5ff", opacity=0.08, lighting=False, pickable=False)

    plotter.add_text("CYBER-THERMAL | REKAP KEBAKARAN JAWA BARAT", position="upper_edge", font_size=12, color="#00e5ff", shadow=True)
    plotter.add_text(f"TAHUN: {int(df['tahun'].iloc[0])} | TOTAL KEBAKARAN: {total_keb} | TOTAL LUAS: {total_luas:.3f} Ha | TOTAL KERUGIAN: Rp {total_rug:,.0f}".replace(",", "."), position=(20, 950), font_size=9, color="#9dffb3", font="courier")
    plotter.add_text("[ KLIK WILAYAH UNTUK DETAIL | SCROLL/DRAG UNTUK NAVIGASI ]", position="lower_edge", font_size=9, color="#7d9bff")

    top5 = df.sort_values("kebakaran", ascending=False).head(5)
    txt_top = "TOP 5 HOT ZONE:\n" + "\n".join([f"{i+1}. {r['nama']} | K:{int(r['kebakaran'])} L:{r['luas']:.3f}" for i, r in top5.iterrows()])
    plotter.add_text(txt_top, position=(20, 160), font_size=9, color="#ff6b1c", font="courier")

    plotter.camera.position = (cx * scale, cy * scale - 150, 280)
    plotter.camera.focal_point = (cx * scale, cy * scale, 0)
    plotter.camera.up = (0, 0, 1)
    plotter.camera.view_angle = 30

    popup_state = {"active": False, "x": 1700, "target": 1250, "full": "", "vis": "", "idx": 0, "last": 0}

    def _update():
        if popup_state["active"]:
            if popup_state["x"] > popup_state["target"]:
                popup_state["x"] -= 40
            else:
                popup_state["x"] = popup_state["target"]
            if popup_state["idx"] < len(popup_state["full"]):
                popup_state["idx"] += 2
                popup_state["vis"] = popup_state["full"][: popup_state["idx"]]
            col = "#00e5ff" if int(time.time() * 6) % 2 == 0 else "#7dffff"
            plotter.add_text(popup_state["vis"] + "\n[ THERMAL SCAN: ACTIVE ]", position=(popup_state["x"], 820), font_size=9, color=col, font="courier", name="popup", shadow=True)
        else:
            plotter.add_text("[ CYBER-HUD ]\nKLIK WILAYAH UNTUK MELIHAT DATA REKAP", position="upper_right", font_size=9, color="#00e5ff", font="courier", name="popup", shadow=True)
        plotter.render()

    def _klik(*args):
        if time.time() - popup_state["last"] < 0.25:
            return
        popup_state["last"] = time.time()
        try:
            mesh = plotter.picked_mesh
            if mesh is None:
                return
            name = mesh.name
            if not name.startswith("reg_"):
                return
            idx_m = meshes.index(name)
            r = data_row[idx_m]
            nm = names[idx_m]
            idx_df = df.index[df["nama_norm"] == r["nama_norm"]]
            if len(idx_df) == 0:
                return
            v = float(vals[idx_df[0]])
            tval = (v - vmin) / (vmax - vmin) if (vmax - vmin) > 1e-12 else 0.0
            if tval >= 0.8:
                st = "CRITICAL"
            elif tval >= 0.6:
                st = "HIGH"
            elif tval >= 0.4:
                st = "MID"
            else:
                st = "LOW"
            rank = int(df.sort_values("kebakaran", ascending=False)["nama_norm"].tolist().index(r["nama_norm"]) + 1)
            txt = "[ CYBER-THERMAL :: WILAYAH DETAIL ]\n" + "=" * 40 + "\n"
            txt += f"[ NAMA WILAYAH   ] : {nm}\n"
            txt += f"[ TAHUN           ] : {int(r['tahun'])}\n"
            txt += f"[ JUMLAH KEBAKARAN] : {int(r['kebakaran'])} KEJADIAN\n"
            txt += f"[ LUAS TERBAKAR   ] : {r['luas']:.3f} Ha\n"
            txt += f"[ JUMLAH KERUGIAN ] : Rp {r['kerugian']:,.0f}\n".replace(",", ".")
            txt += f"[ METRIC NILAI    ] : {v:.2f} ({label_m})\n"
            txt += f"[ STATUS          ] : {st}\n"
            txt += f"[ RANKING         ] : #{rank} DARI {len(df)} WILAYAH\n"
            txt += "=" * 40
            popup_state["full"] = txt
            popup_state["vis"] = ""
            popup_state["idx"] = 0
            popup_state["x"] = 1700
            popup_state["target"] = 1250
            popup_state["active"] = True
        except Exception:
            pass

    if not off_screen:
        plotter.iren.add_timer_event(max_steps=None, duration=40, callback=_update)
        plotter.enable_mesh_picking(callback=_klik, use_picker=True, show=True, show_message=False)

    if screenshot is not None:
        screenshot = Path(screenshot)
        screenshot.parent.mkdir(parents=True, exist_ok=True)
        plotter.show(screenshot=str(screenshot), auto_close=True)
        print(f"Screenshot disimpan: {screenshot}")
    elif tampilkan:
        plotter.show(title="CYBER-THERMAL CHOROPLETH | Rekap Kebakaran Jawa Barat")

    return plotter
