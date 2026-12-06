# MasterCAD AI — open-source plan

Goal: turn MasterCAD AI into a clean, installable, contributor-friendly open-source project
(`mastercad-ai` on PyPI) that converts 2D drawings (DXF, PDF, images) into parametric 3D models.

## Milestones

1. **Scaffold** — new clean repository (`mastercad-ai/`), `src/` layout, `pyproject.toml`, git init.
2. **Intermediate model (`mastercad.core`)** — CAD-agnostic, versioned JSON schema (pydantic):
   parameters, sketches (lines / arcs / circles), features (extrude, cut, revolve), constraints (stored).
3. **DXF parser (`mastercad.parsers.dxf`)** — ezdxf, no LLM: chains entities into closed loops,
   outer loop → base feature, inner loops / circles → through cuts, axis line → revolve,
   `NAME=value` texts → parameters.
4. **CadQuery backend** — IR → solid → STEP / STL. Runs on any OS; the reference backend.
5. **SolidWorks backend** — pywin32 COM (Windows only); fully mockable so tests run everywhere.
6. **Agent (`mastercad.agent`)** — provider-agnostic LLM layer (Gemini, Claude, Mock), keys only from
   `.env`; vision parser for PDF/images → IR; repair loop (build errors are fed back to the LLM).
7. **CLI** — `mastercad convert drawing.dxf --backend cadquery -o model.step`, plus `schema`, `info`.
8. **Examples** — 4 DXF drawings (flange, bracket, shaft, mounting plate) + generated STEP files.
9. **Open-source files** — README (EN + UZ section, Mermaid diagram, roadmap), LICENSE (MIT),
   CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, issue/PR templates, CI (ruff + pytest), docs,
   GOOD_FIRST_ISSUES.
10. **Final report** — `FINAL_REPORT.md` with publish commands and the Claude for Open Source draft.

Work log: `PROGRESS.md`. Design decisions: `DECISIONS.md`.
