import ezdxf
import pytest

from mastercad.core import Arc, Circle, Extrude, Line, Revolve
from mastercad.parsers.dxf import DXFParseError, chain_loops, parse_dxf


def test_flange(examples):
    part = parse_dxf(examples / "flange.dxf")
    assert part.parameters["thickness"] == 12
    base, cut = part.features
    assert isinstance(base, Extrude) and base.distance == "$thickness"
    assert cut.operation == "cut" and cut.distance == "through"
    assert len(cut.sketch.loops) == 7  # bore + 6 bolt holes
    assert isinstance(base.sketch.loops[0].entities[0], Circle)


def test_bracket_polyline_bulges_and_slot(examples):
    part = parse_dxf(examples / "bracket.dxf")
    outer = part.features[0].sketch.loops[0]
    assert sum(isinstance(e, Arc) for e in outer.entities) == 4
    assert len(part.features[1].sketch.loops) == 3  # slot + 2 holes
    assert part.parameters == {"thickness": 8}


def test_shaft_is_revolve(examples):
    part = parse_dxf(examples / "shaft.dxf")
    (feat,) = part.features
    assert isinstance(feat, Revolve)
    assert feat.axis_start[1] == feat.axis_end[1] == 0
    assert part.resolve(feat.angle) == 360


def test_plate_side_view_ignored(examples):
    part = parse_dxf(examples / "mounting_plate.dxf")
    assert any("outside the main contour" in n for n in part.notes)
    assert len(part.features[1].sketch.loops) == 5  # window + 4 holes


def test_thickness_override_and_default(tmp_path):
    doc = ezdxf.new()
    doc.modelspace().add_lwpolyline([(0, 0), (10, 0), (10, 10), (0, 10)], close=True)
    path = tmp_path / "sq.dxf"
    doc.saveas(path)
    assert parse_dxf(path).parameters["thickness"] == 10
    assert any("default" in n for n in parse_dxf(path).notes)
    assert parse_dxf(path, thickness=3).parameters["thickness"] == 3


def test_inch_units_are_scaled(tmp_path):
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 1
    doc.modelspace().add_circle((0, 0), 1)
    path = tmp_path / "inch.dxf"
    doc.saveas(path)
    circle = parse_dxf(path).features[0].sketch.loops[0].entities[0]
    assert circle.radius == pytest.approx(25.4)


def test_fit_spline_reversed_and_scaled(tmp_path):
    doc = ezdxf.new(units=1)
    msp = doc.modelspace()
    msp.add_line((0, 0), (2, 0))
    msp.add_spline([(0, 0), (1, 1), (2, 0)])
    path = tmp_path / "fit.dxf"
    doc.saveas(path)
    loop = parse_dxf(path).features[0].sketch.loops[0]
    curve = loop.entities[1]
    assert curve.type == "spline"
    assert curve.start == pytest.approx((50.8, 0))
    assert curve.end == pytest.approx((0, 0))
    assert loop.bbox() == pytest.approx((0, 0, 50.8, 25.4))


def test_ellipse_arc_uses_rational_weights_and_normal(tmp_path):
    import math

    doc = ezdxf.new(units=4)
    msp = doc.modelspace()
    msp.add_ellipse((0, 0), (4, 0), 0.5, end_param=math.pi, dxfattribs={"extrusion": (0, 0, -1)})
    msp.add_line((-4, 0), (4, 0))
    path = tmp_path / "half.dxf"
    doc.saveas(path)
    loop = parse_dxf(path).features[0].sketch.loops[0]
    assert loop.entities[0].type == "spline"
    assert loop.entities[0].weights[1] == pytest.approx(math.sqrt(0.5))
    assert loop.bbox() == pytest.approx((-4, -2, 4, 0), abs=1e-8)
    assert abs(loop.area()) == pytest.approx(4 * math.pi, rel=0.001)


def test_zero_span_ellipse_is_not_a_full_turn(tmp_path):
    doc = ezdxf.new(units=4)
    doc.modelspace().add_ellipse((0, 0), (8, 0), 0.5, start_param=1, end_param=1)
    path = tmp_path / "empty.dxf"
    doc.saveas(path)
    with pytest.raises(DXFParseError, match="ELLIPSE.*zero span"):
        parse_dxf(path)


def test_short_open_ellipse_is_not_a_hole(tmp_path):
    doc = ezdxf.new(units=4)
    msp = doc.modelspace()
    msp.add_circle((0, 0), 10)
    msp.add_ellipse((0, 0), (8, 0), 0.5, start_param=1, end_param=1.01)
    path = tmp_path / "open.dxf"
    doc.saveas(path)
    part = parse_dxf(path)
    assert len(part.features) == 1
    assert any("open segment" in note for note in part.notes)


def test_periodic_spline_is_reported(tmp_path):
    doc = ezdxf.new(units=4)
    curve = doc.modelspace().add_open_spline([(0, 0), (1, 3), (2, 0)], degree=2)
    curve.dxf.flags |= curve.PERIODIC
    path = tmp_path / "periodic.dxf"
    doc.saveas(path)
    with pytest.raises(DXFParseError, match="SPLINE.*periodic"):
        parse_dxf(path)


def test_reversing_a_spline_reflects_knots_and_reverses_weights(tmp_path):
    doc = ezdxf.new(units=4)
    msp = doc.modelspace()
    msp.add_line((0, 0), (6, 0))
    msp.add_rational_spline(
        [(0.005, 0), (1, 3), (3, 4), (6, 0)], [1, 2, 0.5, 3],
        degree=2, knots=[0, 0, 0, 0.25, 1, 1, 1],
    )
    path = tmp_path / "reverse.dxf"
    doc.saveas(path)
    curve = parse_dxf(path).features[0].sketch.loops[0].entities[1]
    assert curve.control_points == [(6, 0), (3, 4), (1, 3), (0, 0)]  # snap the small gap
    assert curve.knots == [0, 0, 0, 0.75, 1, 1, 1]
    assert curve.weights == [3, 0.5, 2, 1]


def test_tilted_spline_is_reported_unless_filtered_out(tmp_path):
    doc = ezdxf.new(units=4)
    msp = doc.modelspace()
    msp.add_circle((0, 0), 10, dxfattribs={"layer": "PLATE"})
    msp.add_open_spline([(0, 0, 1), (2, 4, 3), (4, 0, 1)], degree=2)
    path = tmp_path / "tilted.dxf"
    doc.saveas(path)
    with pytest.raises(DXFParseError, match="SPLINE.*XY plane"):
        parse_dxf(path)
    assert parse_dxf(path, layer="PLATE").features[0].sketch.loops[0].entities[0].type == "circle"


def test_no_profile(tmp_path):
    doc = ezdxf.new()
    doc.modelspace().add_line((0, 0), (1, 0))
    path = tmp_path / "open.dxf"
    doc.saveas(path)
    with pytest.raises(DXFParseError, match="no closed profile"):
        parse_dxf(path)


def test_unreadable_file(tmp_path):
    path = tmp_path / "bad.dxf"
    path.write_text("not a dxf")
    with pytest.raises(DXFParseError):
        parse_dxf(path)


def test_chain_reverses_segments():
    segs = [Line(start=(0, 0), end=(1, 0)), Line(start=(1, 1), end=(1, 0)), Line(start=(1, 1), end=(0, 0))]
    loops, left = chain_loops(segs)
    assert len(loops) == 1 and not left
    ents = loops[0].entities
    assert ents[1].start == (1, 0) and ents[1].end == (1, 1)


def test_chain_snaps_small_gaps():
    segs = [Line(start=(0, 0), end=(1, 0)), Line(start=(1.005, 0), end=(0, 1)), Line(start=(0, 1), end=(0, 0.004))]
    loops, left = chain_loops(segs)
    assert len(loops) == 1 and not left


def test_parameter_texts(tmp_path):
    doc = ezdxf.new()
    msp = doc.modelspace()
    msp.add_circle((0, 0), 5)
    msp.add_text("T=4,5")
    msp.add_mtext("HOLE_D = 10 mm\\Pnot a param")
    path = tmp_path / "p.dxf"
    doc.saveas(path)
    part = parse_dxf(path)
    assert part.parameters == {"thickness": 4.5, "hole_d": 10}


@pytest.mark.parametrize("label", ["<>", "L1=<>"])
def test_linear_dimension_uses_projected_distance_in_mm(tmp_path, label):
    doc = ezdxf.new(units=ezdxf.units.IN)
    msp = doc.modelspace()
    msp.add_circle((0, 0), 5)
    msp.add_linear_dim(base=(0, 6), p1=(1, 0), p2=(3, 1), text=label).render()
    path = tmp_path / "inch_dim.dxf"
    doc.saveas(path)

    part = parse_dxf(path)
    assert part.parameters["l1"] == pytest.approx(50.8)
    assert len(part.features[0].sketch.loops) == 1


def test_aligned_dimension_uses_distance_between_endpoints(tmp_path):
    doc = ezdxf.new(units=ezdxf.units.MM)
    msp = doc.modelspace()
    msp.add_circle((0, 0), 10)
    dim = msp.add_aligned_dim(p1=(1, 1), p2=(4, 5), distance=2, text="Edge=<>")
    dim.render()
    # ezdxf draws this as a rotated type 0. Exercise a native aligned type 1.
    dim.dimension.dxf.dimtype |= 1
    dim.dimension.dxf.discard("angle")
    path = tmp_path / "aligned.dxf"
    doc.saveas(path)

    assert parse_dxf(path).parameters["edge"] == pytest.approx(5)


def test_unnamed_dimensions_leave_explicit_parameters_alone(tmp_path):
    doc = ezdxf.new(units=ezdxf.units.MM)
    msp = doc.modelspace()
    msp.add_circle((0, 0), 10)
    msp.add_text("L2=7")
    for width, label in [(3, "<>"), (5, " L1 = <> "), (8, "<>"), (9, "L2=<>"), (4, "99")]:
        msp.add_linear_dim(base=(0, 12), p1=(0, 0), p2=(width, 0), text=label).render()
    msp.add_radius_dim(center=(0, 0), radius=10, angle=45, text="RAD=<>").render()
    path = tmp_path / "dimensions.dxf"
    doc.saveas(path)

    with pytest.warns(UserWarning, match=r"'l2' is already 7; a dimension measuring 9"):
        params = parse_dxf(path).parameters
    assert params == {"l1": 5, "l2": 7, "l3": 3, "l4": 8, "thickness": 10}


def test_matching_text_and_dimension_do_not_warn(tmp_path, recwarn):
    doc = ezdxf.new(units=ezdxf.units.MM)
    msp = doc.modelspace()
    msp.add_circle((0, 0), 10)
    msp.add_text("W=6")
    msp.add_linear_dim(base=(0, 12), p1=(0, 0), p2=(6, 0), text="W=<>").render()
    path = tmp_path / "same.dxf"
    doc.saveas(path)

    assert parse_dxf(path).parameters["w"] == 6
    assert not [w for w in recwarn if "DXF parameter" in str(w.message)]


def test_dimension_applies_dimlfac(tmp_path):
    # A detail view drawn at 2:1 shows half the measured length.
    doc = ezdxf.new(units=ezdxf.units.MM)
    msp = doc.modelspace()
    msp.add_circle((0, 0), 10)
    msp.add_linear_dim(
        base=(0, 12), p1=(0, 0), p2=(8, 0), text="D=<>", override={"dimlfac": 0.5}
    ).render()
    path = tmp_path / "dimlfac.dxf"
    doc.saveas(path)

    assert parse_dxf(path).parameters["d"] == pytest.approx(4)
