import math

import pytest

cq = pytest.importorskip("cadquery")

from mastercad.backends import get_backend  # noqa: E402
from mastercad.core import Circle, Extrude, Line, Loop, Part, Revolve, Sketch  # noqa: E402
from mastercad.parsers.dxf import parse_dxf  # noqa: E402

EXPECTED = {
    # analytic volumes (mm3)
    "flange": (math.pi * (60**2 - 20**2) - 6 * math.pi * 5.5**2) * 12,
    "bracket": (100 * 60 - (4 - math.pi) * 100 - (20 * 10 + math.pi * 25) - 2 * math.pi * 4.5**2) * 8,
    "mounting_plate": (160 * 100 - (4 - math.pi) * 100 - 60 * 30 - 4 * math.pi * 4.5**2) * 6,
}


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_example_volumes(examples, name):
    backend = get_backend("cadquery")
    res = backend.build(parse_dxf(examples / f"{name}.dxf"))
    assert res.ok, res.summary()
    assert res.volume_mm3 == pytest.approx(EXPECTED[name], rel=1e-4)


def test_shaft_revolve(examples):
    res = get_backend("cadquery").build(parse_dxf(examples / "shaft.dxf"))
    assert res.ok
    assert res.bbox_mm == pytest.approx((150, 40, 40), abs=1e-3)
    cyl = math.pi * (15**2 * 40 + 20**2 * 60 + 12.5**2 * 50)
    assert res.volume_mm3 == pytest.approx(cyl, rel=0.002)  # minus two 1 mm chamfers


def test_step_roundtrip(tmp_path, plate_json):
    backend = get_backend("cadquery")
    res = backend.build(Part.from_json(plate_json))
    assert res.ok
    out = backend.export(tmp_path / "plate.step")
    shape = cq.importers.importStep(out).val()
    assert shape.Volume() == pytest.approx(100 * 50 * 10 - math.pi * 25 * 10, rel=1e-6)
    assert (tmp_path / "plate.step").read_text().startswith("ISO-10303-21")


def test_spline_edge_step_roundtrip(tmp_path):
    import ezdxf

    doc = ezdxf.new(units=4)
    msp = doc.modelspace()
    msp.add_line((0, 0), (12, 0))
    # The middle pole is off the curve. Interpolating it would double the height.
    msp.add_open_spline([(0, 0), (6, 6), (12, 0)], degree=2)
    path = tmp_path / "arch.dxf"
    doc.saveas(path)
    part = Part.from_json(parse_dxf(path, thickness=3).to_json())
    backend = get_backend("cadquery")
    res = backend.build(part)
    assert res.ok, res.summary()
    shape = cq.importers.importStep(backend.export(tmp_path / "arch.step")).val()
    assert shape.isValid()
    assert shape.BoundingBox().ylen == pytest.approx(3, abs=1e-5)
    # x = 12t, y = 12t(1-t). Integral y dx = 24 mm².
    assert shape.Volume() == pytest.approx(72, rel=1e-5)


@pytest.mark.parametrize("end", [math.tau, 6.2832])
def test_ellipse_with_elliptical_cut(tmp_path, end):
    import ezdxf

    doc = ezdxf.new(units=4)
    doc.modelspace().add_ellipse((1, 2), (12, 0), 0.5, end_param=end)
    doc.modelspace().add_ellipse((1, 2), (0, 3), 0.5)
    path = tmp_path / "washer.dxf"
    doc.saveas(path)
    backend = get_backend("cadquery")
    res = backend.build(parse_dxf(path, thickness=2))
    assert res.ok, res.summary()
    shape = cq.importers.importStep(backend.export(tmp_path / "washer.step")).val()
    assert shape.isValid()
    assert shape.Volume() == pytest.approx(2 * math.pi * (12 * 6 - 3 * 1.5), rel=1e-4)


def test_stl_and_bad_format(tmp_path, plate_json):
    backend = get_backend("cadquery")
    backend.build(Part.from_json(plate_json))
    assert backend.export(tmp_path / "p.stl").endswith("p.stl")
    with pytest.raises(ValueError, match="cannot export"):
        backend.export(tmp_path / "p.dwg")


def _square(x0, y0, s):
    p = [(x0, y0), (x0 + s, y0), (x0 + s, y0 + s), (x0, y0 + s)]
    return Loop(entities=[Line(start=a, end=b) for a, b in zip(p, p[1:] + p[:1])])


def test_cut_that_misses_is_reported():
    part = Part(features=[
        Extrude(id="base", sketch=Sketch(loops=[_square(0, 0, 10)]), distance=5),
        Extrude(id="miss", operation="cut", sketch=Sketch(loops=[_square(50, 50, 5)]), distance="through"),
    ])
    res = get_backend("cadquery").build(part)
    assert not res.ok
    assert res.errors[0].feature_id == "miss"
    assert res.volume_mm3 == pytest.approx(500)


@pytest.mark.parametrize("direction, zmin", [("normal", 0), ("reverse", -6), ("symmetric", -3)])
def test_directions(direction, zmin):
    part = Part(features=[Extrude(sketch=Sketch(loops=[_square(0, 0, 10)]), distance=6, direction=direction)])
    backend = get_backend("cadquery")
    assert backend.build(part).ok
    assert backend.model.val().BoundingBox().zmin == pytest.approx(zmin)


def test_planes_offset_and_union():
    part = Part(parameters={"h": 20}, features=[
        Extrude(sketch=Sketch(loops=[_square(0, 0, 10)]), distance=10),
        Extrude(sketch=Sketch(plane="XY", offset=10, loops=[Loop(entities=[Circle(center=(5, 5), radius=2)])]),
                distance="$h"),
        Extrude(sketch=Sketch(plane="YZ", loops=[_square(0, 0, 10)]), distance=1),
    ])
    backend = get_backend("cadquery")
    res = backend.build(part)
    assert res.ok
    assert res.bbox_mm[2] == pytest.approx(30)


def test_revolve_cut():
    ring = Loop(entities=[Line(start=(0, 0), end=(20, 0)), Line(start=(20, 0), end=(20, 10)),
                          Line(start=(20, 10), end=(0, 10)), Line(start=(0, 10), end=(0, 0))])
    groove = _square(8, 8, 4)
    part = Part(features=[
        Revolve(sketch=Sketch(loops=[ring])),
        Revolve(operation="cut", sketch=Sketch(loops=[groove])),
    ])
    res = get_backend("cadquery").build(part)
    assert res.ok
    assert res.volume_mm3 < math.pi * 100 * 20


def test_zero_distance_rejected():
    part = Part(parameters={"d": 0}, features=[Extrude(sketch=Sketch(loops=[_square(0, 0, 1)]), distance="$d")])
    res = get_backend("cadquery").build(part)
    assert not res.ok
