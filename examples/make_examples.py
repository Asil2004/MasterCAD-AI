"""Regenerate the example DXF drawings in this folder.

    python examples/make_examples.py

Each drawing follows the conventions in docs/dxf-conventions.md.
"""
from __future__ import annotations

import math
from pathlib import Path

import ezdxf

HERE = Path(__file__).resolve().parent


def _new():
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4  # millimetres
    doc.layers.add("OUTLINE", color=7)
    doc.layers.add("DIM", color=3)
    doc.layers.add("AXIS", color=1, linetype="CENTER")
    doc.layers.add("NOTES", color=2)
    return doc


def _note(msp, text, x, y):
    msp.add_text(text, height=3.5, dxfattribs={"layer": "NOTES"}).set_placement((x, y))


def flange():
    """Round flange: Ø120 x 12, bore Ø40, 6 x Ø11 on PCD 90."""
    doc = _new()
    msp = doc.modelspace()
    a = {"layer": "OUTLINE"}
    msp.add_circle((0, 0), 60, dxfattribs=a)
    msp.add_circle((0, 0), 20, dxfattribs=a)
    for i in range(6):
        t = math.radians(60 * i)
        msp.add_circle((45 * math.cos(t), 45 * math.sin(t)), 5.5, dxfattribs=a)
    msp.add_line((-70, 0), (70, 0), dxfattribs={"layer": "AXIS"})
    msp.add_linear_dim(base=(0, 70), p1=(-60, 0), p2=(60, 0), dxfattribs={"layer": "DIM"}).render()
    _note(msp, "THICKNESS=12", -60, -75)
    doc.saveas(HERE / "flange.dxf")


def bracket():
    """Bracket plate with rounded corners (polyline bulges), a slot and two holes; 8 mm thick."""
    doc = _new()
    msp = doc.modelspace()
    a = {"layer": "OUTLINE"}
    # outline 100 x 60 with R10 corners: bulge = tan(90°/4)
    b = math.tan(math.radians(90) / 4)
    pts = [(10, 0, 0), (90, 0, b), (100, 10, 0), (100, 50, b), (90, 60, 0), (10, 60, b), (0, 50, 0), (0, 10, b)]
    msp.add_lwpolyline(pts, format="xyb", close=True, dxfattribs=a)
    # slot 30 x 10 centred at (50, 30): two lines + two half-circle arcs
    msp.add_line((40, 25), (60, 25), dxfattribs=a)
    msp.add_arc((60, 30), 5, -90, 90, dxfattribs=a)
    msp.add_line((60, 35), (40, 35), dxfattribs=a)
    msp.add_arc((40, 30), 5, 90, 270, dxfattribs=a)
    msp.add_circle((15, 15), 4.5, dxfattribs=a)
    msp.add_circle((85, 45), 4.5, dxfattribs=a)
    _note(msp, "THICKNESS=8", 0, -15)
    _note(msp, "MATERIAL: S235", 0, -22)
    doc.saveas(HERE / "bracket.dxf")


def shaft():
    """Stepped shaft (half profile above an axis line) → revolve. Ø30x40 / Ø40x60 / Ø25x50, 1x45° chamfer."""
    doc = _new()
    msp = doc.modelspace()
    a = {"layer": "OUTLINE"}
    pts = [(0, 0), (0, 14), (1, 15), (40, 15), (40, 20), (100, 20), (100, 12.5), (149, 12.5), (150, 11.5),
           (150, 0)]
    for p, q in zip(pts, pts[1:] + pts[:1]):
        msp.add_line(p, q, dxfattribs=a)
    msp.add_line((-10, 0), (160, 0), dxfattribs={"layer": "AXIS"})
    doc.saveas(HERE / "shaft.dxf")


def mounting_plate():
    """160 x 100 plate, R10 corners as separate LINE/ARC entities, a 60 x 30 window, 4 x Ø9 holes;
    also contains a side view (ignored by the parser) and a DIMENSION. THICKNESS=6."""
    doc = _new()
    msp = doc.modelspace()
    a = {"layer": "OUTLINE"}
    w, h, r = 160, 100, 10
    msp.add_line((r, 0), (w - r, 0), dxfattribs=a)
    msp.add_arc((w - r, r), r, 270, 360, dxfattribs=a)
    msp.add_line((w, r), (w, h - r), dxfattribs=a)
    msp.add_arc((w - r, h - r), r, 0, 90, dxfattribs=a)
    msp.add_line((w - r, h), (r, h), dxfattribs=a)
    msp.add_arc((r, h - r), r, 90, 180, dxfattribs=a)
    msp.add_line((0, h - r), (0, r), dxfattribs=a)
    msp.add_arc((r, r), r, 180, 270, dxfattribs=a)
    msp.add_lwpolyline([(50, 35), (110, 35), (110, 65), (50, 65)], close=True, dxfattribs=a)
    for x, y in ((15, 15), (145, 15), (145, 85), (15, 85)):
        msp.add_circle((x, y), 4.5, dxfattribs=a)
    # side view to the right (a separate closed rectangle) — must be ignored
    msp.add_lwpolyline([(200, 0), (206, 0), (206, 100), (200, 100)], close=True, dxfattribs=a)
    msp.add_linear_dim(base=(0, -15), p1=(0, 0), p2=(160, 0), dxfattribs={"layer": "DIM"}).render()
    _note(msp, "THICKNESS=6", 0, -30)
    doc.saveas(HERE / "mounting_plate.dxf")


if __name__ == "__main__":
    for fn in (flange, bracket, shaft, mounting_plate):
        fn()
        print("wrote", fn.__name__)
