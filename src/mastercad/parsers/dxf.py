"""DXF → IR without any LLM.

Conventions (see ``docs/dxf-conventions.md``):

* Profile geometry: LINE, ARC, CIRCLE, ELLIPSE, SPLINE, LWPOLYLINE and 2D POLYLINE entities in model space.
* Excluded from the profile: dimensions, texts, hatches, and entities on layers containing ``DIM``,
  ``TEXT``, ``HATCH``, ``HIDDEN`` or ``TITLE``, and lines with a hidden/dashed linetype.
* Axis lines: entities on a layer containing ``AXIS``/``CENTER``/``CENTRE`` or with a
  centre/dash-dot linetype. If the outer loop lies on one side of such a line and touches it,
  the part is a **revolve** around that line.
* Otherwise the largest closed loop is extruded; closed loops and circles inside it become one
  through-cut feature. Loops outside the outer contour (other views) are ignored with a note.
* Texts of the form ``NAME=value`` become parameters (lower-case). ``THICKNESS`` (or ``T``) is the
  extrusion depth; otherwise the ``thickness`` argument or 10 mm is used.
"""
from __future__ import annotations

import math
import re
import warnings
from collections.abc import Iterable
from pathlib import Path

from mastercad.core.ir import Arc, Circle, Extrude, Line, Loop, Part, Revolve, Sketch, Spline

_IGNORE_LAYER = re.compile(r"DIM|TEXT|HATCH|HIDDEN|TITLE|BORDER|FRAME", re.I)
_AXIS_LAYER = re.compile(r"AXIS|CENTER|CENTRE|CL$", re.I)
_AXIS_LTYPE = re.compile(r"CENTER|CENTRE|DASHDOT|AXIS", re.I)
_HIDDEN_LTYPE = re.compile(r"HIDDEN|DASHED", re.I)
_PARAM_TEXT = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([-+]?\d+(?:[.,]\d+)?)\s*(?:mm)?\s*$")
_DIM_TEXT = re.compile(r"(?:([A-Za-z_][A-Za-z0-9_]*)\s*=\s*)?<>")
_UNIT_SCALE = {0: 1.0, 1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}

DEFAULT_THICKNESS = 10.0
_JOIN_TOL_MM = 0.01


class DXFParseError(ValueError):
    """The DXF does not contain a usable closed profile."""


# --------------------------------------------------------------------------- reading
def _ltype(e) -> str:
    lt = e.dxf.get("linetype", "BYLAYER")
    if lt.upper() == "BYLAYER":
        try:
            lt = e.doc.layers.get(e.dxf.layer).dxf.linetype
        except Exception:  # noqa: BLE001 - layer table may be incomplete
            lt = "CONTINUOUS"
    return lt or "CONTINUOUS"


def _read_dimensions(msp, scale: float, params: dict[str, float]) -> None:
    """Read linear measurements without replacing explicit text parameters."""
    unnamed = []
    for dim in msp.query("DIMENSION"):
        if dim.dimtype not in (0, 1):  # rotated or aligned linear dimension
            continue
        match = _DIM_TEXT.fullmatch(dim.dxf.get("text", "").strip())
        if not match or not (dim.dxf.hasattr("defpoint2") and dim.dxf.hasattr("defpoint3")):
            continue
        # DIMLFAC scales the displayed value, e.g. 0.5 in a detail view drawn at 2:1.
        lfac = dim.override().get("dimlfac", 1.0) or 1.0
        value = dim.get_measurement() * scale * lfac
        if not math.isfinite(value):
            continue
        name = match.group(1)
        if name:
            key = name.lower()
            if key not in params:
                params[key] = value
            elif not math.isclose(params[key], value, rel_tol=1e-6, abs_tol=1e-6):
                warnings.warn(
                    f"DXF parameter {key!r} is already {params[key]:g}; "
                    f"a dimension measuring {value:g} was ignored",
                    stacklevel=2,
                )
        else:
            unnamed.append(value)

    # Reserve names from the whole drawing before numbering bare placeholders.
    index = 1
    for value in unnamed:
        while f"l{index}" in params:
            index += 1
        params[f"l{index}"] = value
        index += 1


def _flatten(entities: Iterable) -> Iterable:
    for e in entities:
        t = e.dxftype()
        if t in ("LWPOLYLINE", "POLYLINE"):
            if t == "POLYLINE" and not e.is_2d_polyline:
                continue
            for v in e.virtual_entities():
                v.dxf.layer = e.dxf.layer
                v.dxf.linetype = e.dxf.get("linetype", "BYLAYER")
                yield v
        else:
            yield e


def _spline(e, k: float) -> Spline:
    from ezdxf import DXFError
    from ezdxf.math import BSpline

    try:
        if e.dxftype() == "ELLIPSE":
            ellipse = e.construction_tool()
            span = ellipse.end_param - ellipse.start_param
            # Some writers round a full turn up to e.g. 6.2832. Reducing it
            # modulo tau would leave a tiny arc and could turn a hole into the outline.
            if math.isclose(span, math.tau, abs_tol=5e-5, rel_tol=0):
                if abs(span - math.tau) * ellipse.major_axis.magnitude * k <= _JOIN_TOL_MM:
                    ellipse.end_param = ellipse.start_param + math.tau
            if ellipse.param_span == 0:
                raise ValueError("zero span")
            curve = BSpline.from_ellipse(ellipse)
        else:
            if e.dxf.flags & e.PERIODIC:
                raise ValueError("periodic splines are not supported")
            # ezdxf also resolves fit-only SPLINEs, including their end tangents.
            curve = e.construction_tool()
        points = curve.control_points
        if not all(math.isclose(p.z * k, points[0].z * k, abs_tol=1e-7, rel_tol=0) for p in points):
            raise ValueError("the curve must be parallel to the XY plane")
        return Spline(
            degree=curve.degree,
            control_points=[(p.x * k, p.y * k) for p in points],
            knots=list(curve.knots()),
            weights=list(curve.weights()) or None,
        )
    except (ValueError, ArithmeticError, DXFError) as exc:
        raise DXFParseError(f"cannot read {e.dxftype()} #{e.dxf.handle}: {exc}") from exc


def _seg(e, k: float):
    """Profile edge in WCS (x, y), scaled to mm."""
    t = e.dxftype()
    if t in ("ELLIPSE", "SPLINE"):
        return _spline(e, k)
    if t == "LINE":
        s, en = e.dxf.start, e.dxf.end
        return Line(start=(s.x * k, s.y * k), end=(en.x * k, en.y * k))
    if t == "ARC":
        ocs = e.ocs()
        c = ocs.to_wcs(e.dxf.center)
        s, en = e.start_point, e.end_point
        ccw = e.dxf.extrusion.z >= 0
        return Arc(center=(c.x * k, c.y * k), start=(s.x * k, s.y * k), end=(en.x * k, en.y * k), ccw=ccw)
    return None


def _reverse(seg):
    if isinstance(seg, Line):
        return Line(start=seg.end, end=seg.start)
    if isinstance(seg, Spline):
        return Spline(
            degree=seg.degree,
            control_points=seg.control_points[::-1],
            knots=[seg.knots[0] + (seg.knots[-1] - u) for u in reversed(seg.knots)],
            weights=seg.weights[::-1] if seg.weights else None,
        )
    return Arc(center=seg.center, start=seg.end, end=seg.start, ccw=not seg.ccw)


def chain_loops(segments: list, tol: float = _JOIN_TOL_MM) -> tuple[list[Loop], list]:
    """Greedy chaining of profile edges. Returns (loops, leftover segments)."""
    pool = [s for s in segments if not isinstance(s, Line) or math.dist(s.start, s.end) > tol]
    loops: list[Loop] = []
    leftovers: list = []
    while pool:
        chain = [pool.pop(0)]
        progressed = True
        while progressed and math.dist(chain[-1].end, chain[0].start) > tol:
            progressed = False
            for i, s in enumerate(pool):
                if math.dist(chain[-1].end, s.start) <= tol:
                    chain.append(pool.pop(i))
                    progressed = True
                    break
                if math.dist(chain[-1].end, s.end) <= tol:
                    chain.append(_reverse(pool.pop(i)))
                    progressed = True
                    break
        if math.dist(chain[-1].end, chain[0].start) <= tol:
            # snap tiny gaps so the loop validates exactly
            fixed = []
            for a, b in zip(chain, chain[1:] + chain[:1]):
                if isinstance(a, Line):
                    fixed.append(Line(start=a.start, end=b.start))
                elif isinstance(a, Spline):
                    # A clamped spline interpolates its first and last poles.
                    fixed.append(a.model_copy(update={"control_points": [*a.control_points[:-1], b.start]}))
                else:
                    fixed.append(Arc(center=a.center, start=a.start, end=b.start, ccw=a.ccw))
            loops.append(Loop(entities=fixed))
        else:
            leftovers.extend(chain)
    return loops, leftovers


def _inside(pt, poly) -> bool:
    x, y = pt
    inside = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def _loop_inside(inner: Loop, outer_poly) -> bool:
    return all(_inside(p, outer_poly) for p in inner.polygon(8)[::2])


def _side(pt, a, b) -> float:
    return (b[0] - a[0]) * (pt[1] - a[1]) - (b[1] - a[1]) * (pt[0] - a[0])


# --------------------------------------------------------------------------- public API
def parse_dxf(path: str | Path, thickness: float | None = None, layer: str | None = None) -> Part:
    """Read a DXF drawing and return the IR :class:`Part`."""
    import ezdxf  # local import keeps `import mastercad` light

    path = Path(path)
    try:
        doc = ezdxf.readfile(str(path))
    except (OSError, ezdxf.DXFStructureError) as exc:
        raise DXFParseError(f"cannot read DXF {path}: {exc}") from exc
    k = _UNIT_SCALE.get(int(doc.header.get("$INSUNITS", 0)), 1.0)
    msp = doc.modelspace()
    notes: list[str] = []

    params: dict[str, float] = {}
    for t in msp.query("TEXT MTEXT"):
        raw = t.plain_text() if t.dxftype() == "MTEXT" else t.dxf.text
        for line in str(raw).splitlines():
            m = _PARAM_TEXT.match(line)
            if m:
                params[m.group(1).lower()] = float(m.group(2).replace(",", "."))
    _read_dimensions(msp, k, params)

    segments, circles, axes = [], [], []
    for e in _flatten(msp.query("LINE ARC CIRCLE ELLIPSE SPLINE LWPOLYLINE POLYLINE")):
        lay = e.dxf.get("layer", "0")
        if layer and lay != layer:
            continue
        lt = _ltype(e)
        if _AXIS_LAYER.search(lay) or _AXIS_LTYPE.search(lt):
            if e.dxftype() == "LINE":
                s, en = e.dxf.start, e.dxf.end
                axes.append(((s.x * k, s.y * k), (en.x * k, en.y * k)))
            continue
        if _IGNORE_LAYER.search(lay) or _HIDDEN_LTYPE.search(lt):
            continue
        if e.dxftype() == "CIRCLE":
            c = e.ocs().to_wcs(e.dxf.center)
            circles.append(Loop(entities=[Circle(center=(c.x * k, c.y * k), radius=e.dxf.radius * k)]))
        else:
            seg = _seg(e, k)
            if seg is not None:
                segments.append(seg)

    loops, leftovers = chain_loops(segments)
    if leftovers:
        notes.append(f"{len(leftovers)} open segment(s) ignored (not part of a closed loop)")
    loops += circles
    if not loops:
        raise DXFParseError(f"{path.name}: no closed profile found")
    loops.sort(key=lambda lp: abs(lp.area()), reverse=True)
    outer = loops[0]
    outer_poly = outer.polygon()
    inner = [lp for lp in loops[1:] if _loop_inside(lp, outer_poly)]
    others = len(loops) - 1 - len(inner)
    if others:
        notes.append(f"{others} closed loop(s) outside the main contour ignored (other views?)")

    name = re.sub(r"[^A-Za-z0-9_-]+", "_", path.stem) or "part"
    revolve_axis = _find_revolve_axis(outer, axes)
    if revolve_axis is not None:
        a, b = revolve_axis
        if inner:
            notes.append(f"{len(inner)} inner loop(s) ignored for the revolve profile")
        feats = [Revolve(id="revolve", sketch=Sketch(plane="XY", loops=[outer]), axis_start=a, axis_end=b,
                         angle="$angle" if "angle" in params else 360.0)]
        return Part(name=name, parameters=params, features=feats, source=f"dxf:{path.name}", notes=notes)

    if "thickness" not in params:
        if "t" in params:
            params["thickness"] = params.pop("t")
        else:
            params["thickness"] = float(thickness) if thickness else DEFAULT_THICKNESS
            if not thickness:
                notes.append(f"no THICKNESS=… text in drawing; default {DEFAULT_THICKNESS:g} mm used")
    elif thickness:
        params["thickness"] = float(thickness)
    feats = [Extrude(id="base", sketch=Sketch(plane="XY", loops=[outer]), distance="$thickness")]
    if inner:
        feats.append(Extrude(id="cutouts", operation="cut", sketch=Sketch(plane="XY", loops=inner),
                             distance="through", direction="symmetric"))
    return Part(name=name, parameters=params, features=feats, source=f"dxf:{path.name}", notes=notes)


def _find_revolve_axis(outer: Loop, axes):
    if not axes:
        return None
    pts = outer.polygon(12)
    span = max(math.dist(p, q) for p in pts[:: max(1, len(pts) // 20)] for q in pts) or 1.0
    tol = 1e-3 * span
    for a, b in axes:
        ln = math.dist(a, b)
        if ln < 1e-9:
            continue
        sides = [_side(p, a, b) / ln for p in pts]
        lo, hi = min(sides), max(sides)
        touches = min(abs(s) for s in sides) <= tol
        if touches and (lo >= -tol or hi <= tol):
            return a, b
    return None
