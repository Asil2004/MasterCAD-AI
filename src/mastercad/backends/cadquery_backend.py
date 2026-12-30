"""CadQuery (OpenCASCADE) backend — the reference backend, runs on any OS."""
from __future__ import annotations

from collections import Counter
from itertools import pairwise
from pathlib import Path

from mastercad.backends.base import Backend, BuildResult, FeatureError
from mastercad.core.ir import Arc, Circle, Line, Loop, Part, Revolve, Sketch, Spline


def _cq():
    try:
        import cadquery as cq
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise ImportError("CadQuery is not installed: pip install 'mastercad-ai[cadquery]'") from exc
    return cq


class CadQueryBackend(Backend):
    name = "cadquery"
    export_formats = ("step", "stp", "stl", "brep")

    def __init__(self) -> None:
        self.cq = _cq()
        self.model = None  # cq.Workplane holding the current solid

    # ------------------------------------------------------------------ geometry helpers
    def _plane(self, sketch: Sketch, part: Part):
        cq = self.cq
        pl = cq.Plane.named(sketch.plane)
        off = part.resolve(sketch.offset)
        if off:
            pl = cq.Plane(origin=pl.origin + pl.zDir * off, xDir=pl.xDir, normal=pl.zDir)
        return pl

    def _spline_edges(self, spline: Spline, world):
        # Edge.makeSpline interpolates points. Here they are poles, not points on the curve.
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
        from OCP.Geom import Geom_BSplineCurve
        from OCP.TColgp import TColgp_Array1OfPnt
        from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal

        n = len(spline.control_points)
        poles = TColgp_Array1OfPnt(1, n)
        weights = TColStd_Array1OfReal(1, n)
        for i, point in enumerate(spline.control_points, 1):
            poles.SetValue(i, world(point).toPnt())
            weights.SetValue(i, spline.weights[i - 1] if spline.weights else 1.0)
        counts = Counter(spline.knots)
        knots = TColStd_Array1OfReal(1, len(counts))
        mults = TColStd_Array1OfInteger(1, len(counts))
        for i, (knot, count) in enumerate(counts.items(), 1):
            knots.SetValue(i, knot)
            mults.SetValue(i, count)
        curve = Geom_BSplineCurve(poles, weights, knots, mults, spline.degree)
        # Keep knot spans as exact edges. Integrating a whole rational ellipse
        # as one edge can give a wrong solid volume even when the wire is valid.
        for start, end in pairwise(counts):
            yield self.cq.Edge(BRepBuilderAPI_MakeEdge(curve, start, end).Edge())

    def _wire(self, loop: Loop, pl):
        cq = self.cq

        def w(p):
            return pl.toWorldCoords((p[0], p[1], 0.0))

        edges = []
        for e in loop.entities:
            if isinstance(e, Circle):
                return cq.Wire.assembleEdges([cq.Edge.makeCircle(e.radius, pnt=w(e.center), dir=pl.zDir)])
            if isinstance(e, Line):
                edges.append(cq.Edge.makeLine(w(e.start), w(e.end)))
            elif isinstance(e, Arc):
                edges.append(cq.Edge.makeThreePointArc(w(e.start), w(e.midpoint()), w(e.end)))
            elif isinstance(e, Spline):
                edges.extend(self._spline_edges(e, w))
        return cq.Wire.assembleEdges(edges)

    def _pending(self, sketch: Sketch, part: Part):
        pl = self._plane(sketch, part)
        wires = [self._wire(lp, pl) for lp in sketch.loops]
        return self.cq.Workplane(pl).add(wires).toPending()

    def _through_length(self, sketch: Sketch) -> float:
        size = 0.0
        if self.model is not None:
            bb = self.model.val().BoundingBox()
            size = bb.DiagonalLength
        for lp in sketch.loops:
            x0, y0, x1, y1 = lp.bbox()
            size = max(size, abs(x1 - x0) + abs(y1 - y0), abs(x0) + abs(y0), abs(x1) + abs(y1))
        return 2.0 * size + 10.0

    def _tool(self, f, part: Part):
        wp = self._pending(f.sketch, part)
        if isinstance(f, Revolve):
            return wp.revolve(part.resolve(f.angle), f.axis_start, f.axis_end)
        if f.distance == "through":
            return wp.extrude(self._through_length(f.sketch), both=True)
        d = part.resolve(f.distance)
        if d <= 0:
            raise ValueError(f"distance must be positive, got {d}")
        if f.direction == "symmetric":
            return wp.extrude(d / 2.0, both=True)
        return wp.extrude(-d if f.direction == "reverse" else d)

    # ------------------------------------------------------------------ Backend API
    def build(self, part: Part) -> BuildResult:
        self.model = None
        errors: list[FeatureError] = []
        for f in part.features:
            try:
                tool = self._tool(f, part)
                if self.model is None:
                    if f.operation == "cut":
                        raise ValueError("cut before any material exists")
                    self.model = tool
                elif f.operation == "add":
                    self.model = self.model.union(tool)
                else:
                    before = self.model.val().Volume()
                    self.model = self.model.cut(tool)
                    if abs(self.model.val().Volume() - before) < 1e-6:
                        errors.append(FeatureError(f.id, "cut does not touch the part (no material removed)"))
            except Exception as exc:  # noqa: BLE001 - every feature failure is reported
                errors.append(FeatureError(f.id or f.type, f"{type(exc).__name__}: {exc}"))
        return self._result(errors)

    def _result(self, errors: list[FeatureError]) -> BuildResult:
        if self.model is None:
            return BuildResult(ok=False, errors=errors or [FeatureError("part", "no solid was built")])
        shape = self.model.val()
        bb = shape.BoundingBox()
        vol = float(shape.Volume())
        valid = bool(shape.isValid())
        if not valid:
            errors.append(FeatureError("part", "resulting solid is not valid"))
        if vol <= 0:
            errors.append(FeatureError("part", "resulting solid has no volume"))
        return BuildResult(ok=not errors, volume_mm3=vol, bbox_mm=(bb.xlen, bb.ylen, bb.zlen), errors=errors)

    def export(self, path: str | Path) -> str:
        if self.model is None:
            raise RuntimeError("nothing built yet")
        ext = self.check_format(path)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if ext == "brep":
            self.model.val().exportBrep(str(path))
        else:
            self.cq.exporters.export(self.model, str(path), exportType="STEP" if ext in ("step", "stp") else "STL")
        return str(path)
