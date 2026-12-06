"""Render isometric SVG previews of the examples into docs/media/ (needs CadQuery).

    python examples/render_previews.py
"""
from __future__ import annotations

from pathlib import Path

import cadquery as cq

from mastercad.backends import get_backend
from mastercad.parsers import parse_dxf

HERE = Path(__file__).resolve().parent
MEDIA = HERE.parent / "docs" / "media"
OPTS = {"width": 360, "height": 260, "marginLeft": 20, "marginTop": 20, "showAxes": False,
        "projectionDir": (1.0, -1.2, 0.9), "strokeWidth": 0.6, "showHidden": False}

if __name__ == "__main__":
    MEDIA.mkdir(parents=True, exist_ok=True)
    for dxf in sorted(HERE.glob("*.dxf")):
        backend = get_backend("cadquery")
        backend.build(parse_dxf(dxf))
        out = MEDIA / f"{dxf.stem}.svg"
        cq.exporters.export(backend.model, str(out), opt=OPTS)
        print("wrote", out)
