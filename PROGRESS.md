# Progress

_Last update: 2026-12-27 (Claude)_

## Recent Changes (2026-12-27 — Claude, PR #12 merged, closes #1)

- [x] Merged PR #12 (external contributor @magixx259): linear `DIMENSION` entities with `<>` / `NAME=<>`
      become parameters in mm (`_read_dimensions` in `src/mastercad/parsers/dxf.py`).
- [x] Follow-up fixes on top of the PR:
      - a named dimension that disagrees with an existing parameter now raises `UserWarning` instead of being dropped silently;
      - the dimension's `DIMLFAC` is applied (2:1 detail views give the value shown on the drawing).
- [x] Tests: 2 new (`test_matching_text_and_dimension_do_not_warn`, `test_dimension_applies_dimlfac`);
      `pytest` 76 passed locally on Windows (Python 3.12.14, ezdxf 1.4.5, CadQuery 2.8.0), `ruff` clean.

## Recent Changes (2026-12-11 — Antigravity)

- [x] Added headless CuraEngine 5.x slicer (`src/mastercad/backends/cura_slicer.py`) configured for
      Ultimaker 2+ (`machine_gcode_flavor=Marlin`, `material_diameter=1.75 mm`, PLA/PETG/ABS/TPU/ASA profiles)
      and ATmega2560 USB port auto-detection (`VID:PID=2341:0010`, `250000` baud).
- [x] Added `mastercad slice` CLI subcommand in `src/mastercad/cli.py`.
- [x] Added unit tests in `tests/test_slicer.py`.

## Recent Changes (2026-12-09 — Antigravity, commit `b58a842`)

- [x] Added cutting-tool IR features (`HelicalFlutes`, `MorseTang`, `CenterHoles`) to `src/mastercad/core/ir.py`.
- [x] Implemented SolidWorks COM builders in `src/mastercad/backends/solidworks_backend.py`:
      - Helical flutes (`ISweepFeatureData` `swFmSweepCut=18`, `TwistControlType=8`) with cylindrical land, 2-stage relief (`12°`/`30°`), and 3-section `InsertCutBlend` smooth spoon runout;
      - GOST 25557 Morse tang (`8°` + `R1.6` revolved dome tip + `R6` concave shoulder flats);
      - GOST 14034-74 center holes (`Form A` / `Form B`, left/right/both ends via `Revolve-Cut`).
- [x] Updated `src/mastercad/parsers/vision.py` prompt for cutting tools and enlarged section views (`G-G`, `A 2:1`, `B 2:1`).
- [x] Set `DEFAULT_GEMINI_MODEL = "gemini-4-neon"` in `src/mastercad/agent/providers.py` (`RECOMMENDED_GEMINI_MODELS` added).
- [x] Extended `tests/fake_solidworks.py` and added `tests/test_tooling.py` (`ruff` clean, `68 passed`).
- [x] Added `CLAUDE.md` two-way agent handover rule (`Antigravity <-> Claude`).

## Done

- [x] Studied the original `MasterCAD_AI/` code (Gemini vision → spec → staged SolidWorks COM build → QC loop);
      decided on a clean repository (see DECISIONS D1). The original folder is untouched.
- [x] `pyproject.toml` (`mastercad-ai`, hatchling, extras, console script), MIT licence, `.gitignore`, `.env.example`.
- [x] `mastercad.core` — IR schema v1.0 (pydantic), JSON Schema export (`docs/schema.json`).
- [x] `mastercad.parsers.dxf` — loop chaining, bulges, units, revolve detection, `NAME=value` parameters,
      other views ignored, `--layer` filter.
- [x] `mastercad.backends.cadquery_backend` — extrude/cut/revolve, offsets, directions, through cuts,
      STEP/STL/BREP export, per-feature error reporting.
- [x] `mastercad.backends.solidworks_backend` — COM mapping, offset planes, equations for parameters; fake-COM tests.
- [x] `mastercad.agent` — Gemini / Claude / Mock providers, `.env` loader, vision prompt, parse → build → repair loop.
- [x] CLI: `convert`, `parse`, `schema`, `--version`.
- [x] 4 example drawings → STEP / STL / IR JSON in `examples/output/` (volumes match hand calculations).
- [x] Tests: 64 passing (49 pass + 3 skip without CadQuery); ruff clean.
- [x] Package build: wheel + sdist pass `twine check`.
- [x] Real SolidWorks 2025 (rev 33.5) run: all 4 examples build, volumes identical to CadQuery. Found and fixed
      3 bugs the mock could not show: late-bound no-arg COM methods appear as properties; `Add2(..., Solve=True)`
      returns -1; `thickness` is a reserved equation name (→ `mc_thickness`). Fake COM now mimics these.
- [x] SVG previews of the examples (`docs/media/`, `examples/render_previews.py`).
- [x] Published to https://github.com/Asil2004/MasterCAD-AI. CI is green on Ubuntu + Windows (py3.10/3.12) after
      fixing a Linux-only bug: MockProvider called Path.is_file() on long JSON text ("File name too long").
- [x] README (EN + UZ), CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, issue/PR templates, CI, docs, GOOD_FIRST_ISSUES.

## In progress / next

- [x] Demo GIF and social preview (`examples/make_demo_media.py`).
- [ ] First vision-LLM run on a real scanned drawing with a real API key (not possible here without spending the
      owner's key; covered by mock tests).

## Unresolved (Hal bo'lmagan)

1. **SolidWorks: editing a global variable does not drive the model (via API).** Variables and the link
   equation `"D1@Boss-Extrude1" = "mc_thickness"` are created and evaluate to the right value right after the build.
   When the variable was changed through the API (delete + re-add of equation 0, then `EvaluateAll` and rebuild), the
   link evaluated to 0 and the volume did not change. Tried: `SetEquation` (not exposed late-bound), delete+add,
   `ForceRebuild3`/`EvaluateAll`. Next step: test in the SolidWorks UI (Equations dialog) and with early-bound
   (makepy) `IEquationMgr.Equation` setter.
2. SolidWorks bounding box axes differ from CadQuery on this machine's part template (its "Front Plane" normal is
   model X). Geometry and volume are identical; only the orientation differs. Documented in the backend docstring.
