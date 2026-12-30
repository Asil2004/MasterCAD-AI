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
from mastercad.core.ir import (
    Arc,
    CenterHoles,
    Circle,
    Extrude,
    HelicalFlutes,
    Line,
    MorseTang,
    Part,
    Revolve,
    Sketch,
    Spline,
)

MM = 0.001  # SolidWorks API works in metres

SW_DEFAULT_TEMPLATE_PART = 8  # swDefaultTemplatePart
END_BLIND, END_THROUGH_ALL, END_MID_PLANE = 0, 1, 6
REF_PLANE_DISTANCE = 8  # swRefPlaneReferenceConstraint_Distance
REF_PLANE_FLIP = 256  # swRefPlaneReferenceConstraint_OptionFlip
SW_FM_SWEEP_CUT = 18  # swFmSweepCut
SW_TWIST_CONSTANT_ALONG_PATH = 8  # swTwistControlConstantTwistAlongPath
SAVE_SILENT = 1

GOST_14034_CENTER_HOLES: dict[float, dict[str, float]] = {
    1.0: {"d1": 2.12, "d2": 3.15, "l_cyl": 1.3},
    1.25: {"d1": 2.65, "d2": 4.0, "l_cyl": 1.6},
    1.6: {"d1": 3.35, "d2": 4.5, "l_cyl": 2.0},
    2.0: {"d1": 4.25, "d2": 6.3, "l_cyl": 2.5},
    2.5: {"d1": 5.3, "d2": 8.0, "l_cyl": 3.1},
    3.15: {"d1": 6.7, "d2": 10.0, "l_cyl": 3.9},
    4.0: {"d1": 8.5, "d2": 12.5, "l_cyl": 5.0},
    5.0: {"d1": 10.6, "d2": 16.0, "l_cyl": 6.3},
    6.3: {"d1": 13.2, "d2": 20.0, "l_cyl": 8.0},
}


def _rot2(pt: tuple[float, float], ang_rad: float) -> tuple[float, float]:
    c, s = math.cos(ang_rad), math.sin(ang_rad)
    return (pt[0] * c - pt[1] * s, pt[0] * s + pt[1] * c)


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
        if any(isinstance(e, Spline) for loop in sketch.loops for e in loop.entities):
            raise ValueError("spline profiles require the CadQuery backend")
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

    def _offset_plane(self, plane_key: str, offset_mm: float):
        base = self._planes[plane_key]
        if abs(offset_mm) < 1e-6:
            return base
        self.doc.ClearSelection2(True)
        base.Select2(False, 0)
        flags = REF_PLANE_DISTANCE | (REF_PLANE_FLIP if offset_mm < 0 else 0)
        pl = self.doc.FeatureManager.InsertRefPlane(flags, abs(offset_mm) * MM, 0, 0, 0, 0)
        if pl is None:
            raise RuntimeError(f"could not create offset plane at {offset_mm} mm on {plane_key}")
        return pl

    def _morse_tang(self, f: MorseTang, part: Part):
        """GOST 25557 Morse tang: revolved 8°+R1.6 domed tip + R6 concave shoulder flat cuts."""
        fm = self.doc.FeatureManager
        mgr = self.doc.SketchManager
        front = self._planes["XY"]

        t_thick = part.resolve(f.thickness)
        t_start = part.resolve(f.start_x)
        t_len = part.resolve(f.length)
        t_end = t_start + t_len
        r_cone = part.resolve(f.r_cone)
        r_sh = part.resolve(f.shoulder_radius)
        r_end = part.resolve(f.end_radius)
        ang_rad = math.radians(max(0.0, min(25.0, part.resolve(f.end_angle_deg))))
        half_t = t_thick / 2.0

        # 1. Revolved domed + R1.6 corner-rounded end cap
        if r_end > 0.2 and r_cone > r_end + 0.5:
            r_join = r_cone - r_end
            x_join = t_end - r_join * math.tan(ang_rad)
            x_arc = x_join - r_end
            p_tip = (t_end, 0.0)
            p_join = (x_join, r_join)
            p_mid = (x_join - r_end * (1.0 - math.cos(math.pi / 4.0)), r_join + r_end * math.sin(math.pi / 4.0))
            p_top = (x_arc, r_cone)
            r_hi, x_hi = r_cone + 3.0, t_end + 2.0

            self.doc.ClearSelection2(True)
            front.Select2(False, 0)
            mgr.InsertSketch(True)
            mgr.AddToDB = True
            try:
                mgr.CreateCenterLine((x_arc - 2.0) * MM, 0.0, 0.0, (x_hi + 2.0) * MM, 0.0, 0.0)
                mgr.CreateLine(p_tip[0] * MM, p_tip[1] * MM, 0.0, p_join[0] * MM, p_join[1] * MM, 0.0)
                mgr.Create3PointArc(
                    p_join[0] * MM, p_join[1] * MM, 0.0,
                    p_top[0] * MM, p_top[1] * MM, 0.0,
                    p_mid[0] * MM, p_mid[1] * MM, 0.0,
                )
                for a, b in (
                    (p_top, (x_arc, r_hi)),
                    ((x_arc, r_hi), (x_hi, r_hi)),
                    ((x_hi, r_hi), (x_hi, 0.0)),
                    ((x_hi, 0.0), p_tip),
                ):
                    mgr.CreateLine(a[0] * MM, a[1] * MM, 0.0, b[0] * MM, b[1] * MM, 0.0)
            finally:
                mgr.AddToDB = False
            mgr.InsertSketch(True)
            fm.FeatureRevolve2(
                True, True, False, True, False, False, 0, 0, 2.0 * math.pi, 0.0,
                False, False, 0.01, 0.01, 0, 0.0, 0.0, True, True, True,
            )

        # 2. Parallel flat cuts with R6 concave shoulder arcs (Mid Plane)
        y_top = max(22.0, r_cone + r_sh + 5.0)
        x_ext = t_end + 5.0
        use_arc = r_sh > 0.2 and r_cone > half_t + 0.1
        xc = t_start
        if use_arc:
            dy = min(r_sh * 0.96, max(0.2, r_cone - half_t))
            dx = math.sqrt(max(0.0, r_sh * r_sh - (r_sh - dy) ** 2))
            xc = min(t_start + dx, t_end - 2.0)
            if xc < t_start + 0.5:
                use_arc = False

        self.doc.ClearSelection2(True)
        front.Select2(False, 0)
        mgr.InsertSketch(True)
        mgr.AddToDB = True
        try:
            for sign in (1.0, -1.0):
                if use_arc:
                    p_top = (xc - r_sh, sign * (half_t + r_sh))
                    p_mid = (
                        xc - r_sh * math.sin(math.pi / 4.0),
                        sign * (half_t + r_sh * (1.0 - math.cos(math.pi / 4.0))),
                    )
                    p_bot = (xc, sign * half_t)
                    p_ei, p_eo, p_so = (x_ext, sign * half_t), (x_ext, sign * y_top), (xc - r_sh, sign * y_top)
                    mgr.Create3PointArc(
                        p_top[0] * MM, p_top[1] * MM, 0.0,
                        p_bot[0] * MM, p_bot[1] * MM, 0.0,
                        p_mid[0] * MM, p_mid[1] * MM, 0.0,
                    )
                    for a, b in ((p_bot, p_ei), (p_ei, p_eo), (p_eo, p_so), (p_so, p_top)):
                        mgr.CreateLine(a[0] * MM, a[1] * MM, 0.0, b[0] * MM, b[1] * MM, 0.0)
                else:
                    pts = [
                        (t_start, sign * half_t),
                        (x_ext, sign * half_t),
                        (x_ext, sign * y_top),
                        (t_start, sign * y_top),
                    ]
                    for a, b in zip(pts, pts[1:] + [pts[0]]):
                        mgr.CreateLine(a[0] * MM, a[1] * MM, 0.0, b[0] * MM, b[1] * MM, 0.0)
        finally:
            mgr.AddToDB = False
        mgr.InsertSketch(True)
        depth_m = max(40.0, r_cone * 4.0) * MM
        return fm.FeatureCut4(
            True, False, False, END_MID_PLANE, END_BLIND, depth_m, 0.0, False, False, False, False,
            0.0, 0.0, False, False, False, False, False, False, True, False, True, False, 0, 0.0, 0.0, False,
        )

    def _draw_flute_sketch(self, plane, r_outer: float, r_core: float, r_out: float,
                           base_deg: float, step_deg: float, land_deg: float,
                           a1_deg: float, w1_mm: float, a2_deg: float, root_r: float,
                           shift_xy: tuple[float, float] = (0.0, 0.0)):
        mgr = self.doc.SketchManager
        base_rad, step_rad, land_rad = math.radians(base_deg), math.radians(step_deg), math.radians(land_deg)
        cl, sl = math.cos(land_rad), math.sin(land_rad)
        p_land = (r_outer * cl, r_outer * sl)
        tx, ty, nx, ny = -sl, cl, -cl, -sl

        a1 = math.radians(max(2.0, min(40.0, a1_deg)))
        w1 = min(w1_mm, r_outer * 0.25)
        p_rel1 = (p_land[0] + w1 * (math.cos(a1) * tx + math.sin(a1) * nx),
                  p_land[1] + w1 * (math.cos(a1) * ty + math.sin(a1) * ny))

        a2 = math.radians(max(math.degrees(a1) + 4.0, min(60.0, a2_deg)))
        d2x, d2y = math.cos(a2) * tx + math.sin(a2) * nx, math.cos(a2) * ty + math.sin(a2) * ny
        cs, ss = math.cos(step_rad), math.sin(step_rad)
        p_root0 = (r_core * cs, r_core * ss)
        gx, gy = math.cos(step_rad - math.radians(78.0)), math.sin(step_rad - math.radians(78.0))
        det = d2x * (-gy) - d2y * (-gx)
        p_back2 = None
        if abs(det) > 1e-6:
            rx, ry = p_root0[0] - p_rel1[0], p_root0[1] - p_rel1[1]
            s_val = (rx * (-gy) - ry * (-gx)) / det
            t_val = (d2x * ry - d2y * rx) / det
            if 0.3 < s_val < r_outer * 1.2 and t_val > 0.3:
                cand = (p_rel1[0] + s_val * d2x, p_rel1[1] + s_val * d2y)
                if r_core + 0.4 < math.hypot(*cand) < r_outer + 0.5:
                    p_back2 = cand
        if p_back2 is None:
            p_back2 = (p_rel1[0] + r_outer * 0.32 * d2x, p_rel1[1] + r_outer * 0.32 * d2y)

        p_edge_in, p_edge_out = (r_outer * cs, r_outer * ss), (r_out * cs, r_out * ss)
        p_land_out = (r_out * cl, r_out * sl)
        mid_ang = land_rad + (step_rad - land_rad) * 0.5
        p_mid_out = (r_out * 1.18 * math.cos(mid_ang), r_out * 1.18 * math.sin(mid_ang))

        sx, sy = shift_xy

        def tr(pt):
            rx, ry = _rot2(pt, base_rad)
            return (rx + sx, ry + sy)

        pts = [tr(p) for p in (p_land, p_rel1, p_back2, p_root0, p_edge_in, p_edge_out, p_mid_out, p_land_out)]
        self.doc.ClearSelection2(True)
        plane.Select2(False, 0)
        mgr.InsertSketch(True)
        mgr.AddToDB = True
        try:
            for a, b in zip(pts, pts[1:] + [pts[0]]):
                mgr.CreateLine(a[0] * MM, a[1] * MM, 0.0, b[0] * MM, b[1] * MM, 0.0)
        finally:
            mgr.AddToDB = False
        mgr.InsertSketch(True)
        return self.doc.FeatureByPositionReverse(0)

    def _helical_flutes(self, f: HelicalFlutes, part: Part):
        """Helical flutes via ISweepFeatureData (ConstantTwistAlongPath) + 3-section Cut-Loft runout."""
        fm = self.doc.FeatureManager
        mgr = self.doc.SketchManager
        front = self._planes["XY"]

        z = f.count
        fl_len = part.resolve(f.length)
        fl_depth = part.resolve(f.depth)
        r_outer = part.resolve(f.r_outer)
        helix_ang = part.resolve(f.helix_angle)
        land_w = part.resolve(f.land_width)
        x_start = part.resolve(f.x_start)
        a1 = part.resolve(f.primary_relief_deg)
        w1 = part.resolve(f.primary_relief_width)
        a2 = part.resolve(f.secondary_relief_deg)
        root_r = part.resolve(f.root_fillet_r)
        is_right = f.hand == "right"

        pitch = part.resolve(f.pitch_mm) if f.pitch_mm is not None else (
            math.pi * 2.0 * r_outer / math.tan(math.radians(helix_ang)) if helix_ang > 0.5 else 0.0
        )
        r_core = max(1.0, r_outer - fl_depth)
        r_out = r_outer + max(1.2, fl_depth * 0.35)
        step_deg = 360.0 / z
        land_deg = min(math.degrees(land_w / max(r_outer, 0.5)), step_deg * 0.45)

        lead_in = 2.0 if x_start <= 1.0 else 0.0
        x_prof = x_start - lead_in
        x_end = x_start + fl_len
        sweep_len = x_end - x_prof
        use_helix = helix_ang > 0.5 and pitch > 1e-3
        twist_rad = (2.0 * math.pi * sweep_len / pitch) if use_helix else 0.0
        twist_deg = math.degrees(twist_rad)
        twist_sign = -1.0 if is_right else 1.0

        runout = part.resolve(f.runout) if f.runout is not None else (
            round(max(8.0, min(18.0, r_outer * 1.4)), 2) if use_helix else 0.0
        )
        r_twist_deg = math.degrees(2.0 * math.pi * runout / pitch) if (use_helix and runout > 1.0) else 0.0

        prof_plane = self._offset_plane("YZ", x_prof)
        runout_planes = [(frac, self._offset_plane("YZ", x_end + runout * frac)) for frac in (0.0, 0.5, 1.0)] if (
            use_helix and runout > 1.0
        ) else []

        last_feat = None
        for i in range(z):
            base_deg = i * step_deg
            prof = self._draw_flute_sketch(
                prof_plane, r_outer, r_core, r_out, base_deg, step_deg, land_deg, a1, w1, a2, root_r,
            )
            if use_helix:
                self.doc.ClearSelection2(True)
                front.Select2(False, 0)
                mgr.InsertSketch(True)
                mgr.AddToDB = True
                try:
                    mgr.CreateLine(x_prof * MM, 0.0, 0.0, x_end * MM, 0.0, 0.0)
                finally:
                    mgr.AddToDB = False
                mgr.InsertSketch(True)
                path = self.doc.FeatureByPositionReverse(0)

                self.doc.ClearSelection2(True)
                prof.Select2(False, 1)
                path.Select2(True, 4)
                fd = fm.CreateDefinition(SW_FM_SWEEP_CUT)
                fd.Profile = prof
                fd.Path = path
                fd.TwistControlType = SW_TWIST_CONSTANT_ALONG_PATH
                fd.SetTwistAngle(twist_rad)
                fd.D1ReverseTwistDir = is_right
                feat = fm.CreateFeature(fd)
            else:
                feat = fm.FeatureCut4(
                    True, False, False, END_BLIND, END_BLIND, sweep_len * MM, 0.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, False, False, True, False, True, False, 0, 0.0, 0.0, False,
                )
            if feat is not None:
                last_feat = feat
                if len(runout_planes) == 3:
                    exit_base = base_deg + twist_sign * twist_deg
                    lift = (r_outer - r_core) + 1.8
                    sks = []
                    for frac, rpl in runout_planes:
                        ang_f = exit_base + twist_sign * r_twist_deg * frac
                        mid_rad = math.radians(ang_f + land_deg + (step_deg - land_deg) * 0.55)
                        sh = lift * (frac * frac)
                        sks.append(self._draw_flute_sketch(
                            rpl, r_outer, r_core, r_out, ang_f, step_deg, land_deg, a1, w1, a2, root_r,
                            shift_xy=(sh * math.cos(mid_rad), sh * math.sin(mid_rad)),
                        ))
                    self.doc.ClearSelection2(True)
                    for idx, sk in enumerate(sks):
                        sk.Select2(idx > 0, 1)
                    fm.InsertCutBlend(False, True, False, 1.0, 0, 0, False, 0.0, 0.0, 0, True, True)
        return last_feat

    def _center_holes(self, f: CenterHoles, part: Part):
        """GOST 14034-74 center holes (Form A/B) via Revolve-Cut on Front Plane."""
        fm = self.doc.FeatureManager
        mgr = self.doc.SketchManager
        front = self._planes["XY"]

        d = part.resolve(f.d)
        total_len = part.resolve(f.total_length)
        is_form_b = f.form == "B"
        std = GOST_14034_CENTER_HOLES.get(d)
        if std is None:
            nearest = min(GOST_14034_CENTER_HOLES, key=lambda k: abs(k - d))
            std = GOST_14034_CENTER_HOLES[nearest] if abs(nearest - d) < 0.05 else {
                "d1": round(d * 2.1, 2), "d2": round(d * 2.85, 2), "l_cyl": round(d * 1.25, 2),
            }
        r0, r1, r2, l_cyl = d / 2.0, std["d1"] / 2.0, std["d2"] / 2.0, std["l_cyl"]
        h2 = ((r2 - r1) / math.tan(math.radians(60.0))) if is_form_b else 0.0
        h1 = (r1 - r0) / math.tan(math.radians(30.0))
        h_tip = r0 / math.tan(math.radians(59.0))
        total_d = h2 + h1 + l_cyl + h_tip

        targets = [(0.0, 1.0), (total_len, -1.0)] if f.ends == "both" else (
            [(0.0, 1.0)] if f.ends == "left" else [(total_len, -1.0)]
        )
        last_feat = None
        for x_face, dx in targets:
            r_out = r2 if is_form_b else r1
            pts = [(x_face - 0.5 * dx, 0.0), (x_face - 0.5 * dx, r_out), (x_face, r_out)]
            if is_form_b:
                pts.append((x_face + h2 * dx, r1))
            pts.extend([(x_face + (h2 + h1) * dx, r0), (x_face + (h2 + h1 + l_cyl) * dx, r0),
                        (x_face + total_d * dx, 0.0)])
            self.doc.ClearSelection2(True)
            front.Select2(False, 0)
            mgr.InsertSketch(True)
            mgr.AddToDB = True
            try:
                mgr.CreateCenterLine((x_face - 1.0 * dx) * MM, 0.0, 0.0, (x_face + (total_d + 1.0) * dx) * MM, 0.0, 0.0)
                for a, b in zip(pts, pts[1:] + [pts[0]]):
                    mgr.CreateLine(a[0] * MM, a[1] * MM, 0.0, b[0] * MM, b[1] * MM, 0.0)
            finally:
                mgr.AddToDB = False
            mgr.InsertSketch(True)
            feat = fm.FeatureRevolve2(
                True, True, False, True, False, False, 0, 0, 2.0 * math.pi, 0.0,
                False, False, 0.01, 0.01, 0, 0.0, 0.0, True, True, True,
            )
            if feat is not None:
                last_feat = feat
        return last_feat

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
                if isinstance(f, MorseTang):
                    feat = self._morse_tang(f, part)
                elif isinstance(f, HelicalFlutes):
                    feat = self._helical_flutes(f, part)
                elif isinstance(f, CenterHoles):
                    feat = self._center_holes(f, part)
                else:
                    axis = (f.axis_start, f.axis_end) if isinstance(f, Revolve) else None
                    self._sketch(f.sketch, part, axis=axis)
                    feat = self._revolve(f, part) if isinstance(f, Revolve) else self._extrude(f, part)
                if feat is None:
                    raise RuntimeError("SolidWorks returned no feature (geometry rejected)")
                built += 1
                if isinstance(f, (Extrude, Revolve)):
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
