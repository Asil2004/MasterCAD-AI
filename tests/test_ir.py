import math

import pytest
from pydantic import ValidationError

from mastercad.core import Arc, Circle, Extrude, Line, Loop, Part, Sketch, Spline, json_schema


def square(size=10.0):
    p = [(0, 0), (size, 0), (size, size), (0, size)]
    return Loop(entities=[Line(start=a, end=b) for a, b in zip(p, p[1:] + p[:1])])


@pytest.mark.parametrize("changes", [
    {"weights": [1, 0, 1]},
    {"weights": [1, math.inf, 1]},
    {"weights": [1, 1]},
    {"knots": [0, 0, 0, 1, 1]},
    {"knots": [0, 0, 0, 1, 0, 1]},
    {"knots": [0, 0, 1, 2, 2, 2]},
    {"degree": 1, "control_points": [(0, 0), (1, 0), (1, 1), (0, 1)], "knots": [0, 0, 1, 1, 2, 2]},
    {"degree": 3},
])
def test_invalid_spline(changes):
    data = dict(degree=2, control_points=[(0, 0), (1, 2), (3, 0)], knots=[0, 0, 0, 1, 1, 1])
    with pytest.raises(ValidationError):
        Spline(**(data | changes))


def test_roundtrip(plate_json):
    part = Part.from_json(plate_json)
    again = Part.from_json(part.to_json())
    assert again == part
    assert part.resolve("$thickness") == 10
    assert [f.id for f in part.features] == ["base", "hole"]


def test_open_loop_rejected():
    with pytest.raises(ValidationError, match="not closed"):
        Loop(entities=[Line(start=(0, 0), end=(1, 0)), Line(start=(1, 0), end=(1, 1))])


def test_circle_must_be_alone():
    with pytest.raises(ValidationError, match="only entity"):
        Loop(entities=[Circle(center=(0, 0), radius=1), Line(start=(0, 0), end=(0, 0))])


def test_unknown_parameter_rejected():
    with pytest.raises(ValidationError, match="unknown parameter"):
        Part(features=[Extrude(sketch=Sketch(loops=[square()]), distance="$nope")])


def test_first_feature_must_add():
    with pytest.raises(ValidationError, match="first feature"):
        Part(features=[Extrude(operation="cut", sketch=Sketch(loops=[square()]))])


def test_bad_parameter_name():
    with pytest.raises(ValidationError, match="invalid parameter"):
        Part(parameters={"1x": 2}, features=[Extrude(sketch=Sketch(loops=[square()]))])


def test_default_ids():
    part = Part(features=[Extrude(sketch=Sketch(loops=[square()]))])
    assert part.features[0].id == "extrude_1"


def test_area_and_bbox():
    lp = square(10)
    assert lp.area() == pytest.approx(100)
    assert lp.bbox() == (0, 0, 10, 10)
    circle = Loop(entities=[Circle(center=(0, 0), radius=1)])
    assert abs(circle.area()) == pytest.approx(math.pi, rel=0.01)


@pytest.mark.parametrize("ccw, expected", [(True, (0, 1)), (False, (0, -1))])
def test_arc_midpoint(ccw, expected):
    arc = Arc(center=(0, 0), start=(1, 0), end=(-1, 0), ccw=ccw)
    mx, my = arc.midpoint()
    assert (round(mx, 9), round(my, 9)) == expected
    assert arc.radius == 1


def test_json_schema_has_features():
    schema = json_schema()
    assert "features" in schema["properties"]
    assert schema["title"] == "Part"
