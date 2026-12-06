# Design decisions

Each entry: the decision, then why.

## D1. A new, clean repository instead of publishing the existing working folder
The original `MasterCAD_AI/` folder contains private material (business notes, logs, generated
datasets, user drawings, local backups, machine-specific SolidWorks probes) and is tightly coupled to
one Windows + SolidWorks + Gemini setup. Publishing it as-is would risk leaking personal data and would
not run for anyone without SolidWorks. The open-source project is therefore a fresh repository
(`mastercad-ai/`) that ports the proven ideas (intermediate spec → staged CAD build → verification,
COM call signatures, revolve-frame handling) into a small, tested, OS-independent core.
Nothing in the original folder was deleted or moved.

## D2. CadQuery is the primary (reference) backend
CadQuery is open source, pip-installable on Windows/macOS/Linux, built on OpenCASCADE, exports STEP/STL
natively and is scriptable without a GUI. That means every contributor and the CI can build real
solids and STEP files. SolidWorks stays as a second backend (Windows + licence only).

## D3. pydantic v2 models for the intermediate representation (IR)
Gives validation with readable errors (which are fed back to the LLM in the repair loop) and an exported
JSON Schema (`mastercad schema`) for documentation and for other tools — no hand-written schema to drift.

## D4. Arcs are stored as centre + start + end + direction
That is what DXF provides natively (no precision loss) and every backend can derive a mid point
(CadQuery `threePointArc`, SolidWorks `CreateArc`). Angles in degrees, lengths in millimetres.

## D5. Parameters are first-class: numbers or `"$name"` references
Feature values (distance, angle, …) may reference `parameters`. The DXF parser turns `NAME=value`
text entities into parameters; the SolidWorks backend writes them as global variables (Equation
Manager) and links the feature dimensions, so the model stays parametric in SolidWorks.
CadQuery has no persistent parameter tree, so it simply resolves them.

## D6. Explicit, documented DXF conventions instead of guessing
A DXF has no 3D information. Rules (see `docs/dxf-conventions.md`): the largest closed loop is the
base profile, closed loops/circles inside it are through-cuts, a line on an `AXIS`/`CENTER` layer turns
the part into a revolve, `THICKNESS=…` text (or `--thickness`) gives the extrusion depth. Predictable
behaviour is easier to test, document and extend than heuristics.

## D7. LLM providers behind one tiny interface; keys only from the environment
`LLMProvider.generate(prompt, attachments) -> str`. Gemini (`google-genai`) and Claude (`anthropic`)
are optional extras, imported lazily; `MockProvider` makes the vision path testable offline. Keys are
read from environment variables / `.env` only; `.env` is git-ignored and `.env.example` is committed.
Default models are configurable via `MASTERCAD_GEMINI_MODEL` / `MASTERCAD_CLAUDE_MODEL`.

## D8. Agent = parse → validate → build → check → repair (bounded)
The original project showed that a single LLM pass is not reliable on real drawings; feeding concrete
errors back (validation errors, failed features, empty/invalid solids) helps. The open-source agent keeps
this loop with a hard limit (default 3 attempts) and keeps the best result.

## D9. SolidWorks backend is mock-testable
All COM access goes through an injectable `app` object. Tests use a fake SolidWorks object that records
calls, so the backend's logic (sketch entity mapping, feature calls, parameter equations) runs in CI on
Linux. Real-SolidWorks behaviour is marked as "requires manual verification".

## D10. `src/` layout, hatchling build, MIT licence, ruff + pytest
Standard, low-maintenance choices that new contributors already know.

## D11. Verify on real SolidWorks, and teach the fake COM object what it taught us
The mock let the backend logic be tested anywhere, but the first real run failed immediately (late-bound
no-argument methods are properties). Each real-world behaviour found (property-style methods, `Add2` solve flag,
reserved equation names such as `thickness`) was fixed in the backend **and** reproduced in
`tests/fake_solidworks.py`, so CI guards against regressions without a licence.

## D12. Reserved SolidWorks equation names get an `mc_` prefix
SolidWorks rejects some global-variable names (verified: `thickness`). Rather than renaming IR parameters,
the backend retries with `mc_<name>` and exposes the mapping in `SolidWorksBackend.global_variables`.
