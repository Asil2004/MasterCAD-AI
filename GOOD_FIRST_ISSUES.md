# Good first issues

Ready-to-file tasks for new contributors. Each one is small, has a clear "done" and touches one area.
Maintainers: copy each section into a GitHub issue with the `good first issue` label.

---

### 1. Read `DIMENSION` entities into parameters
**Area:** `parsers/dxf.py` · **Done when:** a linear dimension with text override `<>` or a name like
`L1=<>` becomes a parameter (`l1`) with the measured value; test with an `ezdxf`-generated drawing.

### 2. Support `ELLIPSE` and `SPLINE` entities in DXF outlines
**Area:** `parsers/dxf.py`, `core/ir.py` · **Done when:** a new `spline` entity type (fit/control points) exists in
the IR, the CadQuery backend builds it, and a DXF with a spline edge converts to STEP. Document it in
`docs/ir-schema.md`.

### 3. `mastercad info drawing.dxf`
**Area:** `cli.py` · **Done when:** a new sub-command prints layers, entity counts per type, units, closed loops
found and parameters — useful for debugging drawings. Add a CLI test.

### 4. Blind (non-through) pockets from DXF
**Area:** `parsers/dxf.py` · **Done when:** inner loops on a layer named `POCKET_<depth>` (e.g. `POCKET_3`)
become a cut with `distance: 3` instead of a through cut; volume test added.

### 5. Hatch-based section views for revolve parts
**Area:** `parsers/dxf.py` · **Done when:** if a `HATCH` boundary touches the axis line, it is used as the revolve
profile (common in section drawings of bushings).

### 6. Ukrainian / Russian / Uzbek DXF texts for parameters
**Area:** `parsers/dxf.py` · **Done when:** `ТОЛЩИНА=12`, `S=12` and `QALINLIK=12` are recognised as thickness;
table of aliases documented in `docs/dxf-conventions.md`.

### 7. Render preview PNGs for the examples
**Area:** `examples/`, docs · **Done when:** a script exports an isometric PNG per example (e.g. CadQuery SVG export
converted to PNG), and the README examples table shows thumbnails.

### 8. `--units inch` output option
**Area:** `backends/cadquery_backend.py`, `cli.py` · **Done when:** STEP/STL can be written in inches;
round-trip test checks the scale.

### 9. Mirror and linear-pattern features in the IR
**Area:** `core/ir.py`, both backends · **Done when:** a `pattern_linear` feature (count, spacing, direction,
feature ids) is defined, built by CadQuery, mapped to `FeatureLinearPattern` in the SolidWorks backend (mock test),
and documented.

### 10. Benchmark harness for the vision path
**Area:** new `benchmarks/` folder · **Done when:** a script runs a provider over a folder of drawings with
reference IR JSON files and reports per-drawing volume error and feature-count match, using `MockProvider` in CI.
