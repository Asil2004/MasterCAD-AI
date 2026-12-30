# How MasterCAD reads a DXF

A DXF drawing is 2D, so a few simple, predictable rules decide how it becomes 3D.
They are implemented in `src/mastercad/parsers/dxf.py`.

## Geometry that is used

* `LINE`, `ARC`, `CIRCLE`, `ELLIPSE`, `SPLINE`, `LWPOLYLINE` (including bulge arcs) and 2D `POLYLINE` in model space.
* Units come from `$INSUNITS` (inch, foot, mm, cm, m); unit-less drawings are treated as millimetres.
* Profile edges may be drawn in either direction. End points within 0.01 mm are joined to form
  closed loops. Open chains are ignored and reported as a note.
* Use **CadQuery** for ellipses, elliptical arcs and splines. Ellipses become rational quadratic
  splines. For a spline drawn with fit points, ezdxf computes the control points first.
  Curves must lie in a plane parallel to XY. Periodic or unclamped splines raise a parse error.
  Put unsupported construction geometry on a separate layer and select the profile with `--layer`.

## Geometry that is ignored

* `DIMENSION`, `TEXT`, `MTEXT`, `HATCH` entities (dimensions and texts can supply parameters, see below).
* Entities on layers whose name contains `DIM`, `TEXT`, `HATCH`, `HIDDEN`, `TITLE`, `BORDER` or `FRAME`.
* Entities with a hidden/dashed linetype.
* Closed loops that lie **outside** the largest loop — usually other views of the same part.
  Use `--layer FRONT` (CLI) or `parse_dxf(path, layer="FRONT")` to pick one view explicitly.

## Prismatic parts (default)

1. The closed loop with the largest area is the outline → `extrude` feature `base`.
2. Every closed loop or circle inside it → one `cut` feature `cutouts`, through all.
3. Depth: a text `THICKNESS=12` (or `T=12`) in the drawing, else `--thickness`, else 10 mm (with a note).

## Turned parts

If a `LINE` is on a layer named like `AXIS`, `CENTER`, `CENTRE` (or uses a centre / dash-dot linetype) **and** the
outline lies entirely on one side of that line while touching it, the outline is treated as a half profile and
revolved 360° around the line. Add `ANGLE=180` text to revolve a partial body.

## Parameters

Any text of the form `NAME=value` (optionally followed by `mm`) becomes a parameter named `name` (lower case).
Rotated and aligned linear dimensions with `NAME=<>` use the measured distance in millimetres.
For example, `L1=<>` spanning two inches gives `l1=50.8`. Plain `<>` dimensions take the first
available names `l1`, `l2`, … in drawing order. Explicit text parameters take precedence,
then the first named measurement; if a later value differs, the parser keeps the first one and
emits a `UserWarning`. The dimension's `DIMLFAC` (linear scale factor, e.g. `0.5` in a 2:1 detail
view) is applied, so the parameter equals the value shown on the drawing.
Literal dimension labels and non-linear dimensions are ignored.

Features reference parameters as `"$name"`; the SolidWorks backend turns them into global variables and equations.

## Tips for preparing drawings

* Draw only one view on the outline layer, or put other views on their own layers.
* Make sure the outline is really closed (CAD "join" / `PEDIT` helps).
* Put centre lines on an `AXIS` or `CENTER` layer.
