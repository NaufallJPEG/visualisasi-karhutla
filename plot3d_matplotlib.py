"""Plot 3D scatter hotspot (matplotlib): X=Longitude, Y=Latitude, Z=jam deteksi."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

WARNA = {"Low": "skyblue", "Medium": "orange", "High": "red"}


def _baca(path: Path, sheet: str) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path)
    try:
        df = pd.read_excel(path, sheet_name=sheet)
    except ValueError:
        df = pd.read_excel(path, sheet_name="Detail")
    if not {"Latitude", "Longitude", "Waktu"}.issubset(df.columns):
        df = pd.read_excel(path, sheet_name="Detail")
    return df


def buat_plot_3d(file, sheet="Detail", simpan=None, tampilkan=True) -> None:
    """Buat plot 3D. Dipanggil dari proses terpisah agar tidak saling blok
    dengan jendela globe."""
    import matplotlib

    if not tampilkan:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d import Axes3D  # noqa: F401

    df = _baca(Path(file), sheet)
    t = pd.to_datetime(df["Waktu"].astype(str).str.replace(" WIB", "", regex=False),
                       format="%H:%M")
    df["Jam"] = t.dt.hour + t.dt.minute / 60

    fig = plt.figure(figsize=(10, 8))
    ax = fig.add_subplot(111, projection="3d")
    for conf, warna in WARNA.items():
        d = df[df["Confidence"] == conf]
        ax.scatter(d["Longitude"], d["Latitude"], d["Jam"], c=warna, s=12,
                   alpha=0.6, label=f"{conf} ({len(d)})")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_zlabel("Waktu deteksi (jam WIB)")
    ax.set_title("Sebaran Hotspot - Plot 3D")
    ax.legend(title="Confidence")
    ax.view_init(30, 185)
    plt.tight_layout()
    if simpan:
        plt.savefig(simpan, dpi=150)
    if tampilkan:
        plt.show()