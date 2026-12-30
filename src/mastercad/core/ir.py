"""CAD-independent intermediate representation (IR) of a part.

A part is a list of *features* applied in order. Each feature owns one *sketch*: a plane plus one or
more closed *loops* made of lines, arcs, circles and splines. All lengths are millimetres, angles degrees.

Numeric feature values may be plain numbers or ``"$name"`` references into ``Part.parameters``.
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, field_validator, model_validator

SCHEMA_VERSION = "1.0"

Point = tuple[float, float]
Number = Union[float, str]  # float or "$parameter"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- sketch entities
class Line(_Model):
    type: Literal["line"] = "line"
    start: Point
    end: Point


class Arc(_Model):
    """Circular arc from ``start`` to ``end`` around ``center``; ``ccw`` gives the direction."""

    type: Literal["arc"] = "arc"
    center: Point
    start: Point
    end: Point
    ccw: bool = True

    @property
    def radius(self) -> float:
        return math.dist(self.center, self.start)

    def midpoint(self) -> Point:
        cx, cy = self.center
        a0 = math.atan2(self.start[1] - cy, self.start[0] - cx)
        a1 = math.atan2(self.end[1] - cy, self.end[0] - cx)
        sweep = (a1 - a0) % (2 * math.pi)
        if not self.ccw:
            sweep -= 2 * math.pi
        if abs(sweep) < 1e-12:
            sweep = 2 * math.pi if self.ccw else -2 * math.pi
        am = a0 + sweep / 2
        r = self.radius
        return (cx + r * math.cos(am), cy + r * math.sin(am))


class Circle(_Model):
    type: Literal["circle"] = "circle"
    center: Point
    radius: float = Field(gt=0)


class Spline(_Model):
    """Clamped B-spline, with repeated knots and optional rational weights."""

    model_config = ConfigDict(allow_inf_nan=False)
    type: Literal["spline"] = "spline"
    degree: int = Field(ge=1, le=25)
    control_points: list[Point] = Field(min_length=2)
    knots: list[float]
    weights: list[PositiveFloat] | None = None

    @model_validator(mode="after")
    def _validate_curve(self) -> Spline:
        n, order = len(self.control_points), self.degree + 1
        if n < order or len(self.knots) != n + order:
            raise ValueError("spline needs at least degree + 1 poles and n + degree + 1 knots")
        if self.weights is not None and len(self.weights) != n:
            raise ValueError("spline needs one weight per control point")
        if any(a > b for a, b in zip(self.knots, self.knots[1:])):
            raise ValueError("spline knots must be non-decreasing")
        counts = list(Counter(self.knots).values())
        if len(counts) < 2 or counts[0] != order or counts[-1] != order:
            raise ValueError("spline end knots must each occur degree + 1 times")
        if any(m > self.degree for m in counts[1:-1]):
            raise ValueError("discontinuous spline")
        return self

    @property
    def start(self) -> Point:
        return self.control_points[0]

    @property
    def end(self) -> Point:
        return self.control_points[-1]

    def sampled(self, steps: int) -> list[Point]:
        """Sample each knot span for outline tests only. The backend uses the poles."""
        from ezdxf.math import BSpline

        curve = BSpline(self.control_points, order=self.degree + 1, knots=self.knots, weights=self.weights)
        knots = list(dict.fromkeys(curve.knots()))
        params = (a + (b - a) * i / steps for a, b in zip(knots, knots[1:]) for i in range(steps))
        return [(p.x, p.y) for p in curve.points(params)]


Entity = Annotated[Union[Line, Arc, Circle, Spline], Field(discriminator="type")]


class Loop(_Model):
    """A closed contour: a single circle or edges joined end-to-start."""

    entities: list[Entity] = Field(min_length=1)

    @model_validator(mode="after")
    def _closed(self) -> Loop:
        ents = self.entities
        if any(isinstance(e, Circle) for e in ents):
            if len(ents) != 1:
                raise ValueError("a circle must be the only entity of its loop")
            return self
        tol = 1e-3
        for a, b in zip(ents, ents[1:] + ents[:1]):
            if math.dist(a.end, b.start) > tol:
                raise ValueError(
                    f"loop is not closed: {a.type} ends at {a.end} but next starts at {b.start}"
                )
        return self

    def area(self) -> float:
        """Signed area (positive = counter-clockwise). Curves are sampled."""
        pts = self.polygon()
        return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))

    def polygon(self, arc_steps: int = 24) -> list[Point]:
        pts: list[Point] = []
        for e in self.entities:
            if isinstance(e, Circle):
                return [
                    (e.center[0] + e.radius * math.cos(t), e.center[1] + e.radius * math.sin(t))
                    for t in (2 * math.pi * i / 64 for i in range(64))
                ]
            if isinstance(e, Line):
                pts.append(e.start)
            elif isinstance(e, Spline):
                pts.extend(e.sampled(arc_steps))
            else:
                cx, cy = e.center
                a0 = math.atan2(e.start[1] - cy, e.start[0] - cx)
                a1 = math.atan2(e.end[1] - cy, e.end[0] - cx)
                sweep = (a1 - a0) % (2 * math.pi)
                if not e.ccw:
                    sweep -= 2 * math.pi
                for i in range(arc_steps):
                    t = a0 + sweep * i / arc_steps
                    pts.append((cx + e.radius * math.cos(t), cy + e.radius * math.sin(t)))
        return pts

    def bbox(self) -> tuple[float, float, float, float]:
        xs, ys = zip(*self.polygon())
        return min(xs), min(ys), max(xs), max(ys)


class Constraint(_Model):
    """Sketch constraint (stored and exported; enforced only by constraint-aware backends)."""

    kind: Literal["horizontal", "vertical", "coincident", "concentric", "equal", "tangent", "distance"]
    refs: list[str] = Field(default_factory=list)
    value: Number | None = None


class Sketch(_Model):
    plane: Literal["XY", "XZ", "YZ"] = "XY"
    offset: Number = 0.0
    loops: list[Loop] = Field(min_length=1)
    constraints: list[Constraint] = Field(default_factory=list)


# --------------------------------------------------------------------------- features
class Extrude(_Model):
    """Extrude the sketch along the plane normal. ``operation='cut'`` removes material."""

    type: Literal["extrude"] = "extrude"
    id: str = ""
    operation: Literal["add", "cut"] = "add"
    sketch: Sketch
    distance: Number | Literal["through"] = 10.0
    direction: Literal["normal", "reverse", "symmetric"] = "normal"


class Revolve(_Model):
    """Revolve the sketch around an axis lying in the sketch plane."""

    type: Literal["revolve"] = "revolve"
    id: str = ""
    operation: Literal["add", "cut"] = "add"
    sketch: Sketch
    axis_start: Point = (0.0, 0.0)
    axis_end: Point = (1.0, 0.0)
    angle: Number = 360.0


class HelicalFlutes(_Model):
    """Helical cutting flutes with cylindrical land, 2-stage relief (12°/30°), R0.5 root, and smooth runout."""

    type: Literal["helical_flutes"] = "helical_flutes"
    id: str = ""
    operation: Literal["cut"] = "cut"
    count: int = Field(ge=1, le=24, default=4)
    length: Number = 60.0
    depth: Number = 5.0
    r_outer: Number = 10.0
    helix_angle: Number = 20.0
    pitch_mm: Number | None = None
    land_width: Number = 0.5
    primary_relief_deg: Number = 12.0
    primary_relief_width: Number = 1.5
    secondary_relief_deg: Number = 30.0
    root_fillet_r: Number = 0.5
    hand: Literal["right", "left"] = "right"
    x_start: Number = 0.0
    runout: Number | None = None


class MorseTang(_Model):
    """Morse taper flat tang (GOST 25557 / DIN 228) with domed 8°+R1.6 tip and R6 concave shoulders."""

    type: Literal["morse_tang"] = "morse_tang"
    id: str = ""
    operation: Literal["cut"] = "cut"
    thickness: Number = 6.3
    start_x: Number = 164.0
    length: Number = 16.0
    r_cone: Number = 6.75
    shoulder_radius: Number = 6.0
    end_radius: Number = 1.6
    end_angle_deg: Number = 8.0


class CenterHoles(_Model):
    """GOST 14034-74 center holes (Form A or Form B) on left, right, or both shaft ends."""

    type: Literal["center_holes"] = "center_holes"
    id: str = ""
    operation: Literal["cut"] = "cut"
    form: Literal["A", "B"] = "B"
    d: Number = 1.6
    ends: Literal["both", "left", "right"] = "both"
    total_length: Number = 180.0


Feature = Annotated[
    Union[Extrude, Revolve, HelicalFlutes, MorseTang, CenterHoles],
    Field(discriminator="type"),
]


class Part(_Model):
    schema_version: str = SCHEMA_VERSION
    name: str = "part"
    units: Literal["mm"] = "mm"
    material: str | None = None
    parameters: dict[str, float] = Field(default_factory=dict)
    features: list[Feature] = Field(min_length=1)
    source: str | None = Field(default=None, description="Where the IR came from (file, parser).")
    notes: list[str] = Field(default_factory=list)

    @field_validator("parameters")
    @classmethod
    def _names(cls, v: dict[str, float]) -> dict[str, float]:
        for k in v:
            if not k.replace("_", "").isalnum() or k[0].isdigit():
                raise ValueError(f"invalid parameter name {k!r}")
        return v

    @model_validator(mode="after")
    def _check(self) -> Part:
        if self.features[0].operation != "add":
            raise ValueError("the first feature must add material (operation='add')")
        for i, f in enumerate(self.features):
            if not f.id:
                f.id = f"{f.type}_{i + 1}"
            for val in _numbers_of(f):
                self.resolve(val)  # raises on unknown parameter
        return self

    def resolve(self, value: Number) -> float:
        """Turn a number or ``"$name"`` into a float."""
        if isinstance(value, str):
            name = value[1:] if value.startswith("$") else value
            if name not in self.parameters:
                raise ValueError(f"unknown parameter {value!r}")
            return float(self.parameters[name])
        return float(value)

    def to_json(self, **kw) -> str:
        return self.model_dump_json(indent=2, **kw)

    @classmethod
    def from_json(cls, text: str) -> Part:
        return cls.model_validate_json(text)


def _numbers_of(f: Extrude | Revolve | HelicalFlutes | MorseTang | CenterHoles):
    if isinstance(f, Extrude):
        yield f.sketch.offset
        if f.distance != "through":
            yield f.distance
    elif isinstance(f, Revolve):
        yield f.sketch.offset
        yield f.angle
    elif isinstance(f, HelicalFlutes):
        for v in (
            f.length, f.depth, f.r_outer, f.helix_angle, f.land_width,
            f.primary_relief_deg, f.primary_relief_width, f.secondary_relief_deg,
            f.root_fillet_r, f.x_start,
        ):
            yield v
        if f.pitch_mm is not None:
            yield f.pitch_mm
        if f.runout is not None:
            yield f.runout
    elif isinstance(f, MorseTang):
        for v in (f.thickness, f.start_x, f.length, f.r_cone, f.shoulder_radius, f.end_radius, f.end_angle_deg):
            yield v
    elif isinstance(f, CenterHoles):
        yield f.d
        yield f.total_length


def json_schema() -> dict:
    """JSON Schema of :class:`Part` (used by docs and by the LLM prompt)."""
    return Part.model_json_schema()
