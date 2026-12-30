import math

import pytest

from fake_solidworks import FakeSldWorks
from mastercad.backends.solidworks_backend import END_MID_PLANE, END_THROUGH_ALL, MM, SolidWorksBackend
from mastercad.core import Part
from mastercad.parsers.dxf import parse_dxf


def build(part, **kw):
    app = FakeSldWorks(**kw)
    backend = SolidWorksBackend(app=app)
    return app, backend, backend.build(part)


def test_spline_is_reported_before_opening_a_sketch(tmp_path):
    import ezdxf

    doc = ezdxf.new(units=4)
    doc.modelspace().add_ellipse((0, 0), (4, 0), 0.5)
    path = tmp_path / "ellipse.dxf"
    doc.saveas(path)
    app, _, res = build(parse_dxf(path))
    assert not res.ok
    assert res.errors[0].feature_id == "base"
    assert "CadQuery" in res.summary()
    assert not app.calls("InsertSketch")


def test_plate_calls(plate_json):
    app, backend, res = build(Part.from_json(plate_json))
    assert res.ok, res.summary()
    assert res.volume_mm3 == pytest.approx(15000)
    assert res.bbox_mm == pytest.approx((100, 50, 10))
    assert len(app.calls("CreateLine")) == 4
    (circle,) = app.calls("CreateCircleByRadius")
    assert circle == pytest.approx((50 * MM, 25 * MM, 0, 5 * MM))
    (ext,) = app.calls("FeatureExtrusion3")
    assert ext[5] == pytest.approx(10 * MM)
    (cut,) = app.calls("FeatureCut4")
    assert cut[0] is False and cut[3] == cut[4] == END_THROUGH_ALL
    assert len(cut) == 27


def test_parameters_become_equations(plate_json):
    app, _, _ = build(Part.from_json(plate_json))
    eqs = app.doc.eq.equations
    assert '"mc_thickness" = 10' in eqs  # "thickness" is reserved in SolidWorks equations
    assert '"hole_r" = 5' in eqs
    assert '"D1@FeatureExtrusion31" = "mc_thickness"' in eqs


def test_flange_uses_front_plane_and_symmetric_cut(examples):
    app, _, res = build(parse_dxf(examples / "flange.dxf"))
    assert res.ok
    selected = [n for n, _ in app.log if n.endswith("Select2")]
    assert set(selected) == {"Front Plane.Select2"}
    assert len(app.calls("CreateCircleByRadius")) == 8


def test_revolve_adds_centerline(examples):
    app, _, res = build(parse_dxf(examples / "shaft.dxf"))
    assert res.ok
    (axis,) = app.calls("CreateCenterLine")
    assert axis[1] == axis[4] == 0
    (rev,) = app.calls("FeatureRevolve2")
    assert rev[3] is False  # not a cut
    assert rev[8] == pytest.approx(2 * math.pi)


def test_bracket_arcs_direction(examples):
    app, _, _ = build(parse_dxf(examples / "bracket.dxf"))
    arcs = app.calls("CreateArc")
    assert len(arcs) == 6  # 4 corners + 2 slot ends
    assert all(a[-1] in (1, -1) for a in arcs)


def test_failed_feature_reported(plate_json):
    app, _, res = build(Part.from_json(plate_json), fail={2})
    assert not res.ok
    assert res.errors[0].feature_id == "hole"


def test_offset_and_symmetric():
    part = Part.model_validate({
        "features": [{"type": "extrude", "distance": 8, "direction": "symmetric",
                      "sketch": {"plane": "XZ", "offset": -5,
                                 "loops": [{"entities": [{"type": "circle", "center": [0, 0], "radius": 3}]}]}}]})
    app, _, res = build(part)
    assert res.ok
    (plane,) = app.calls("InsertRefPlane")
    assert plane[0] == 8 | 256 and plane[1] == pytest.approx(5 * MM)
    assert ("Top Plane.Select2", (False, 0)) in app.log
    assert app.calls("FeatureExtrusion3")[0][3] == END_MID_PLANE


def test_export(tmp_path, plate_json):
    app, backend, _ = build(Part.from_json(plate_json))
    out = backend.export(tmp_path / "plate.SLDPRT")
    assert app.doc.saved == [out]
    with pytest.raises(ValueError):
        backend.export(tmp_path / "plate.obj")


def test_export_before_build():
    with pytest.raises(RuntimeError):
        SolidWorksBackend(app=FakeSldWorks()).export("x.step")
