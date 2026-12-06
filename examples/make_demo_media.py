"""Render docs/media/demo.gif and docs/media/social-preview.png from the example drawings.

    pip install matplotlib pillow
    python examples/make_demo_media.py

Left: the 2D DXF profile as MasterCAD reads it. Right: the 3D solid CadQuery builds from it, rotating.
"""
from __future__ import annotations

import io
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402
from PIL import Image  # noqa: E402

from mastercad.backends import get_backend  # noqa: E402
from mastercad.core import Revolve  # noqa: E402
from mastercad.parsers import parse_dxf  # noqa: E402

HERE = Path(__file__).resolve().parent
MEDIA = HERE.parent / "docs" / "media"
BG, FG, ACCENT, MUTED = "#0d1117", "#e6edf3", "#58a6ff", "#8b949e"
EXAMPLES = ["flange", "bracket", "shaft", "mounting_plate"]
FRAMES = 18


def mesh(name):
    part = parse_dxf(HERE / f"{name}.dxf")
    backend = get_backend("cadquery")
    res = backend.build(part)
    verts, tris = backend.model.val().tessellate(0.3, 0.3)
    v = np.array([(p.x, p.y, p.z) for p in verts])
    return part, res, v, np.array(tris)


def draw_profile(ax, part):
    ax.set_facecolor(BG)
    for f in part.features:
        color = ACCENT if f.operation == "add" else "#f0883e"
        for lp in f.sketch.loops:
            pts = lp.polygon(32)
            xs, ys = zip(*(pts + pts[:1]))
            ax.plot(xs, ys, color=color, lw=1.6)
        if isinstance(f, Revolve):
            (x0, y0), (x1, y1) = f.axis_start, f.axis_end
            ax.plot([x0, x1], [y0, y1], color=MUTED, lw=1, ls="-.")
    ax.set_aspect("equal")
    ax.margins(0.08)
    ax.axis("off")


def draw_solid(ax, v, tris, azim):
    ax.set_facecolor(BG)
    faces = v[tris]
    n = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    az = np.radians(azim)
    el = np.radians(28)
    view = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    keep = n @ view > 0  # back-face culling: mplot3d's depth sort is unreliable for hidden faces
    faces, n = faces[keep], n[keep]
    light = np.array([np.cos(az) * 0.4, np.sin(az) * 0.4, 0.82])
    shade = 0.35 + 0.65 * np.clip(np.abs(n @ (light / np.linalg.norm(light))), 0, 1)
    base = np.array([0.35, 0.62, 1.0])
    colors = np.clip(base[None, :] * shade[:, None], 0, 1)
    ax.add_collection3d(Poly3DCollection(faces, facecolors=colors, edgecolors=colors, linewidths=0.3))
    c = (v.max(0) + v.min(0)) / 2
    r = (v.max(0) - v.min(0)).max() / 2
    ax.set_xlim(c[0] - r, c[0] + r)
    ax.set_ylim(c[1] - r, c[1] + r)
    ax.set_zlim(c[2] - r, c[2] + r)
    ax.set_box_aspect((1, 1, 1), zoom=1.45)
    ax.view_init(elev=28, azim=azim)
    ax.axis("off")


def frame(name, part, res, v, tris, azim, size=(8, 4.2)):
    fig = plt.figure(figsize=size, dpi=100, facecolor=BG)
    fig.text(0.03, 0.93, f"$ mastercad convert examples/{name}.dxf -o {name}.step",
             color=FG, family="monospace", fontsize=11)
    ax1 = fig.add_axes([0.03, 0.12, 0.42, 0.74])
    draw_profile(ax1, part)
    fig.text(0.24, 0.06, "2D drawing (DXF)", color=MUTED, ha="center", fontsize=10)
    ax2 = fig.add_axes([0.50, 0.08, 0.48, 0.82], projection="3d")
    draw_solid(ax2, v, tris, azim)
    kind = "revolve" if isinstance(part.features[0], Revolve) else "extrude + cut"
    fig.text(0.74, 0.06, f"3D solid · {kind} · {res.volume_mm3:,.0f} mm³".replace(",", " "),
             color=MUTED, ha="center", fontsize=10)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def social_preview(data):
    fig = plt.figure(figsize=(12.8, 6.4), dpi=100, facecolor=BG)
    fig.text(0.06, 0.78, "MasterCAD AI", color=FG, fontsize=54, weight="bold")
    fig.text(0.06, 0.66, "2D engineering drawings → parametric 3D CAD", color=ACCENT, fontsize=24)
    fig.text(0.06, 0.57, "DXF · PDF · images  →  CadQuery · SolidWorks  →  STEP", color=MUTED, fontsize=17)
    fig.text(0.06, 0.10, "open source (MIT)   ·   Python   ·   github.com/Asil2004/MasterCAD-AI",
             color=MUTED, fontsize=14, family="monospace")
    for i, (_part, _res, v, tris) in enumerate(data.values()):
        ax = fig.add_axes([0.04 + i * 0.235, 0.18, 0.22, 0.36], projection="3d")
        draw_solid(ax, v, tris, 35 + 25 * i)
    fig.savefig(MEDIA / "social-preview.png", facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    MEDIA.mkdir(parents=True, exist_ok=True)
    data = {n: mesh(n) for n in EXAMPLES}
    frames = []
    for name, (part, res, v, tris) in data.items():
        for k in range(FRAMES):
            frames.append(frame(name, part, res, v, tris, azim=-60 + 360 * k / FRAMES))
    frames = [f.quantize(colors=96, method=Image.Quantize.MEDIANCUT) for f in frames]
    out = MEDIA / "demo.gif"
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=110, loop=0, optimize=True)
    print("wrote", out, f"{out.stat().st_size / 1e6:.1f} MB, {len(frames)} frames")
    social_preview(data)
    print("wrote", MEDIA / "social-preview.png")
