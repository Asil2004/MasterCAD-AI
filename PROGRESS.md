# Progress

_Last update: 2026-12-06_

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
- [x] README (EN + UZ), CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, issue/PR templates, CI, docs, GOOD_FIRST_ISSUES.

## In progress / next

- [ ] Verification of the SolidWorks backend on real SolidWorks (see FINAL_REPORT.md for the result).
- [ ] Demo GIF (`docs/media/demo.gif`).
- [ ] First vision-LLM run on a real scanned drawing with a real API key (not possible here without spending the
      owner's key; covered by mock tests).

## Unresolved (Hal bo'lmagan)

_(nothing yet)_
