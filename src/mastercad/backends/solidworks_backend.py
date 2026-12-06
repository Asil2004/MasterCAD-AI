"""SolidWorks backend over the COM API (Windows + pywin32 + a SolidWorks licence).

Every COM call goes through ``self.app`` so tests can inject a fake application object.
Safety: the backend never closes documents it did not create and never kills SolidWorks processes.

Mapping:
  * IR planes XY / XZ / YZ → the first three reference planes of the part template
    (Front / Top / Right in the standard template). Non-standard templates may orient differently
    (e.g. a template whose Front Plane normal is model X gives the same solid, rotated).
  * Verified on SolidWorks 2025 (revision 33.5) with the four example drawings.
  * Sketch entities → ``CreateLine`` / ``CreateArc`` / ``CreateCircleByRadius`` (metres).
  * extrude add → ``FeatureExtrusion3``; extrude cut → ``FeatureCut4``; revolve → ``FeatureRevolve2``
    with a sketch centre line as the axis.
  * ``Part.parameters`` → global variables in the Equation Manager; feature depths that reference a
    parameter get an equation ``"D1@<feature>" = "<parameter>"`` so the model stays parametric.
"""
from __future__ import annotations

import math
from pathlib import Path

from mastercad.backends.base import Backend, BuildResult, FeatureError
from mastercad.core.ir import Arc, Circle, Extrude, Line, Part, Revolve, Sketch

MM = 0.001  # SolidWorks API works in metres

SW_DEFAULT_TEMPLATE_PART = 8  # swDefaultTemplatePart
END_BLIND, END_THROUGH_ALL, END_MID_PLANE = 0, 1, 6
REF_PLANE_DISTANCE = 8  # swRefPlaneReferenceConstraint_Distance
REF_PLANE_FLIP = 256  # swRefPlaneReferenceConstraint_OptionFlip
SAVE_SILENT = 1


def _call0(obj, name: str):
    """Call a no-argument COM method. With late binding (win32com dynamic dispatch) such methods are often
    exposed as properties, so ``obj.FirstFeature()`` fails with "Member not found"; support both forms."""
    attr = getattr(obj, name)
    if not callable(attr):
        return attr
    try:
        return attr()
    except Exception:  # noqa: BLE001 - a returned COM object is "callable" but has no default member
        return attr


def connect_solidworks():  # pragma: no cover - needs Windows + SolidWorks
    try:
        import win32com.client
    except ImportError as exc:
        raise ImportError(
            "SolidWorks backend needs pywin32 on Windows: pip install 'mastercad-ai[solidworks]'"
        ) from exc
    app = win32com.client.Dispatch("SldWorks.Application")
    app.Visible = True
    return app


class SolidWorksBackend(Backend):
    name = "solidworks"
    export_formats = ("sldprt", "step", "stp", "stl", "igs", "iges", "x_t")

    def __init__(self, app=None) -> None:
        self._app = app
        self.doc = None
        self._planes: dict[str, object] = {}
        self.global_variables: dict[str, str] = {}

    @property
    def app(self):
        if self._app is None:
            self._app = connect_solidworks()
        return self._app

    # ------------------------------------------------------------------ document / planes
    def _new_part(self):
        template = self.app.GetUserPreferenceStringValue(SW_DEFAULT_TEMPLATE_PART)
        doc = self.app.NewDocument(template, 0, 0, 0)
        if doc is None:
            raise RuntimeError("SolidWorks could not create a new part (check the default part template)")
        self.doc = doc
        self._planes = {}
        feat = _call0(doc, "FirstFeature")
        found = []
        while feat is not None and len(found) < 3:
            if _call0(feat, "GetTypeName2") == "RefPlane":
                found.append(feat)
            feat = _call0(feat, "GetNextFeature")
        if len(found) < 3:
            raise RuntimeError("template does not have three default reference planes")
        self._planes = dict(zip(("XY", "XZ", "YZ"), found))

    def _select_plane(self, sketch: Sketch, part: Part):
        base = self._planes[sketch.plane]
        off = part.resolve(sketch.offset)
        self.doc.ClearSelection2(True)
        base.Select2(False, 0)
        if not off:
            return
        flags = REF_PLANE_DISTANCE | (REF_PLANE_FLIP if off < 0 else 0)
        plane = self.doc.FeatureManager.InsertRefPlane(flags, abs(off) * MM, 0, 0, 0, 0)
        if plane is None:
            raise RuntimeError(f"could not create an offset plane at {off} mm")
        self.doc.ClearSelection2(True)
        plane.Select2(False, 0)

    def _sketch(self, sketch: Sketch, part: Part, axis=None):
        self._select_plane(sketch, part)
        mgr = self.doc.SketchManager
        mgr.InsertSketch(True)
        mgr.AddToDB = True
        try:
            for loop in sketch.loops:
                for e in loop.entities:
                    if isinstance(e, Circle):
                        mgr.CreateCircleByRadius(e.center[0] * MM, e.center[1] * MM, 0, e.radius * MM)
                    elif isinstance(e, Line):
                        mgr.CreateLine(e.start[0] * MM, e.start[1] * MM, 0, e.end[0] * MM, e.end[1] * MM, 0)
                    elif isinstance(e, Arc):
                        mgr.CreateArc(e.center[0] * MM, e.center[1] * MM, 0, e.start[0] * MM, e.start[1] * MM, 0,
                                      e.end[0] * MM, e.end[1] * MM, 0, 1 if e.ccw else -1)
            if axis is not None:
                (x1, y1), (x2, y2) = axis
                mgr.CreateCenterLine(x1 * MM, y1 * MM, 0, x2 * MM, y2 * MM, 0)
        finally:
            mgr.AddToDB = False
        mgr.InsertSketch(True)  # close the sketch; it stays selected for the feature

    # ------------------------------------------------------------------ features
    def _extrude(self, f: Extrude, part: Part):
        fm = self.doc.FeatureManager
        reverse = f.direction == "reverse"
        if f.distance == "through":
            single, t1, t2, depth = False, END_THROUGH_ALL, END_THROUGH_ALL, 0.0
        else:
            depth = part.resolve(f.distance) * MM
            single = True
            t1 = END_MID_PLANE if f.direction == "symmetric" else END_BLIND
            t2 = END_BLIND
        if f.operation == "add":
            return fm.FeatureExtrusion3(single, False, reverse, t1, t2, depth, 0.0, False, False, False, False,
                                        0.0, 0.0, False, False, False, False, True, True, True, 0, 0, False)
        return fm.FeatureCut4(single, False, reverse, t1, t2, depth, 0.0, False, False, False, False,
                              0.0, 0.0, False, False, False, False, False, False, True, False, True, False,
                              0, 0.0, 0.0, False)

    def _revolve(self, f: Revolve, part: Part):
        angle = math.radians(part.resolve(f.angle))
        return self.doc.FeatureManager.FeatureRevolve2(
            True, True, False, f.operation == "cut", False, False, 0, 0, angle, 0.0,
            False, False, 0.01, 0.01, 0, 0.0, 0.0, True, True, True)

    def _parameters(self, part: Part, links: list[tuple[str, str]]) -> list[FeatureError]:
        errors: list[FeatureError] = []
        if not part.parameters:
            return errors
        try:
            eqm = _call0(self.doc, "GetEquationMgr")
            # Verified on SolidWorks 2025 (rev 33): Add2(..., Solve=True) returns -1 and adds nothing, so solve
            # later; some names (e.g. "thickness") are reserved in equations — those get an "mc_" prefix.
            names: dict[str, str] = {}
            for name, value in part.parameters.items():
                for cand in (name, f"mc_{name}"):
                    if eqm.Add2(-1, f'"{cand}" = {value:g}', False) >= 0:
                        names[name] = cand
                        break
                else:
                    errors.append(FeatureError("parameters", f"global variable {name!r} rejected by SolidWorks"))
            for dim, name in links:
                if name in names and eqm.Add2(-1, f'"{dim}" = "{names[name]}"', False) < 0:
                    errors.append(FeatureError("parameters", f"could not link {dim} to {names[name]!r}"))
            _call0(eqm, "EvaluateAll")
            self.global_variables = names
        except Exception as exc:  # noqa: BLE001
            errors.append(FeatureError("parameters", f"equations not written: {exc}"))
        return errors

    def build(self, part: Part) -> BuildResult:
        errors: list[FeatureError] = []
        try:
            self._new_part()
        except Exception as exc:  # noqa: BLE001
            return BuildResult(ok=False, errors=[FeatureError("document", str(exc))])
        links: list[tuple[str, str]] = []
        built = 0
        for f in part.features:
            try:
                axis = (f.axis_start, f.axis_end) if isinstance(f, Revolve) else None
                self._sketch(f.sketch, part, axis=axis)
                feat = self._revolve(f, part) if isinstance(f, Revolve) else self._extrude(f, part)
                if feat is None:
                    raise RuntimeError("SolidWorks returned no feature (geometry rejected)")
                built += 1
                value = f.angle if isinstance(f, Revolve) else f.distance
                if isinstance(value, str) and value != "through":
                    links.append((f"D1@{feat.Name}", value.lstrip("$")))
            except Exception as exc:  # noqa: BLE001
                errors.append(FeatureError(f.id, f"{type(exc).__name__}: {exc}"))
            finally:
                self.doc.ClearSelection2(True)
        errors += self._parameters(part, links)
        self.doc.ForceRebuild3(False)
        vol, bbox = self._measure()
        if built == 0:
            errors.append(FeatureError("part", "no feature was built"))
        return BuildResult(ok=not errors and vol > 0, volume_mm3=vol, bbox_mm=bbox, errors=errors)

    def _measure(self):
        try:
            mp = _call0(self.doc.Extension, "CreateMassProperty")
            vol = float(mp.Volume) * 1e9
        except Exception:  # noqa: BLE001
            vol = 0.0
        try:
            box = self.doc.GetPartBox(True)
            bbox = tuple(abs(box[i + 3] - box[i]) / MM for i in range(3))
        except Exception:  # noqa: BLE001
            bbox = None
        return vol, bbox

    def export(self, path: str | Path) -> str:
        if self.doc is None:
            raise RuntimeError("nothing built yet")
        self.check_format(path)
        path = Path(path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        ok = self.doc.SaveAs3(str(path), 0, SAVE_SILENT)
        if ok not in (0, True):
            raise RuntimeError(f"SolidWorks could not save {path} (code {ok})")
        return str(path)
