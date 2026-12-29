# MasterCAD AI

**Turn 2D engineering drawings into parametric 3D CAD models.**

[![CI](https://github.com/Asil2004/MasterCAD-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Asil2004/MasterCAD-AI/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Status: alpha](https://img.shields.io/badge/status-alpha-orange)

MasterCAD AI reads a drawing — a **DXF** file, or a **PDF / image** read by a vision LLM — turns it into a small,
CAD-independent intermediate model (sketches, features, named dimensions) and builds a solid in
**CadQuery** (any OS, exports STEP/STL) or **SolidWorks** (Windows, through the COM API, writing the dimensions as
global variables).

```bash
mastercad convert examples/flange.dxf --backend cadquery -o flange.step
```

![MasterCAD AI demo: DXF drawings converted to 3D solids](docs/media/demo.gif)

## Why

Re-modelling legacy 2D drawings by hand is slow, repetitive work in every machine shop and engineering class.
MasterCAD AI automates the boring part — sketch → extrude/cut/revolve → named dimensions — and keeps the result
editable instead of producing a dead mesh.

## Features

| Capability | Status |
|---|---|
| DXF → 3D without any API key (lines, arcs, circles, polylines with bulges, units) | ✅ works |
| Extrude of the main outline, through-cuts for holes / slots / windows | ✅ works |
| Turned parts: half profile + axis line → revolve | ✅ works |
| `NAME=value` texts in the DXF → named parameters | ✅ works |
| CadQuery backend → STEP / STL / BREP | ✅ works, tested in CI |
| SolidWorks backend (COM): sketches, extrude, cut, revolve | ✅ verified on SolidWorks 2025 (all 4 examples, volumes identical to CadQuery); mock-tested in CI |
| SolidWorks global variables + equations linked to feature dimensions | ⚠️ written and linked; driving the model by editing a variable is not verified yet |
| PDF / PNG / JPG via a vision LLM (Gemini or Claude) with a validate → build → repair loop | ⚠️ implemented and tested with a mock provider; accuracy depends on the model and the drawing |
| Linear DIMENSION measurements (`<>` or `NAME=<>`) as parameters | ✅ works |
| Blind pockets, fillets, chamfers, threads, patterns in the IR | 🗓 planned |
| Multi-view DXF reasoning (front + side view → depth) | 🗓 planned |
| FreeCAD / Onshape backends | 🗓 planned |

## Installation

> The package is not on PyPI yet — until the first release, install from source.

```bash
git clone https://github.com/Asil2004/MasterCAD-AI
cd MasterCAD-AI
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[cadquery,dev]"
pytest
```

Optional extras (after the PyPI release the same extras work with `pip install mastercad-ai[...]`):

| Extra | Adds |
|---|---|
| `cadquery` | CadQuery backend (STEP / STL on any OS) |
| `gemini` | Google Gemini provider for PDF / image drawings |
| `claude` | Anthropic Claude provider for PDF / image drawings |
| `solidworks` | pywin32 for the SolidWorks backend (Windows only) |
| `dev` | pytest and ruff |

## Quick start

```bash
# 1. DXF → STEP (no API key needed)
mastercad convert examples/flange.dxf -o flange.step

# 2. Look at / edit the intermediate model, then build from it
mastercad parse examples/bracket.dxf -o bracket.json
mastercad convert bracket.json -o bracket.step -o bracket.stl

# 3. A scanned drawing through a vision LLM (put the key in .env, see .env.example)
cp .env.example .env
mastercad convert drawing.pdf --provider gemini -o part.step

# 4. Build in SolidWorks (Windows); dimensions become global variables
mastercad convert examples/flange.dxf --backend solidworks -o flange.SLDPRT
```

For inch output, run `mastercad convert examples/flange.dxf --units inch -o flange.step -o flange.stl`.
CadQuery writes the unit into STEP. STL stores only coordinates, so select inches in the
receiving application. The default is `--units mm`. Drawing dimensions, thickness, the JSON
model and build measurements stay in millimetres. Inch output requires CadQuery and applies
to every output in the command (`.step`, `.stp`, `.stl`). In Python, use
`get_backend("cadquery", units="inch")`.

Python API:

```python
from mastercad.parsers import parse_dxf
from mastercad.backends import get_backend

part = parse_dxf("examples/shaft.dxf")
backend = get_backend("cadquery")
print(backend.build(part).summary())
backend.export("shaft.step")
```

## Examples

| Preview | Drawing | What it shows | Result |
|---|---|---|---|
| <img src="docs/media/flange.svg" width="160" alt="flange"> | [`flange.dxf`](examples/flange.dxf) | circles, bore, 6 bolt holes, `THICKNESS=12` | [`flange.step`](examples/output/flange.step) — 113 794.8 mm³ |
| <img src="docs/media/bracket.svg" width="160" alt="bracket"> | [`bracket.dxf`](examples/bracket.dxf) | polyline with bulge arcs, slot built from lines + arcs | [`bracket.step`](examples/output/bracket.step) — 44 067.1 mm³ |
| <img src="docs/media/shaft.svg" width="160" alt="shaft"> | [`shaft.dxf`](examples/shaft.dxf) | stepped shaft, chamfers, axis on the `AXIS` layer → revolve | [`shaft.step`](examples/output/shaft.step) — 128 132.0 mm³ |
| <img src="docs/media/mounting_plate.svg" width="160" alt="mounting_plate"> | [`mounting_plate.dxf`](examples/mounting_plate.dxf) | separate LINE/ARC corners, window, side view ignored | [`mounting_plate.step`](examples/output/mounting_plate.step) — 83 158.1 mm³ |

The test-suite checks these volumes against hand calculations. Regenerate the drawings with
`python examples/make_examples.py`, the previews with `python examples/render_previews.py` and the demo GIF with
`python examples/make_demo_media.py`. How DXF files are interpreted: [docs/dxf-conventions.md](docs/dxf-conventions.md).

## Architecture

```mermaid
flowchart LR
    DXF[DXF file] -->|ezdxf, no LLM| P1[parsers.dxf]
    IMG[PDF / image] -->|vision LLM| P2[parsers.vision]
    JSON[IR JSON] --> IR
    P1 --> IR[(core: intermediate model<br/>sketches · features · parameters)]
    P2 --> IR
    subgraph agent [agent]
      PRV[providers: Gemini · Claude · Mock]
      LOOP[parse → validate → build → check → repair]
    end
    PRV --- P2
    IR --> LOOP
    LOOP --> CQ[backends.cadquery]
    LOOP --> SW[backends.solidworks<br/>COM / pywin32]
    CQ --> OUT1[STEP · STL · BREP]
    SW --> OUT2[SLDPRT · STEP<br/>+ global variables]
    LOOP -. errors fed back .-> PRV
```

* `mastercad.core` — pydantic models. JSON Schema: [docs/schema.json](docs/schema.json); explained in
  [docs/ir-schema.md](docs/ir-schema.md).
* `mastercad.parsers` — `dxf` (deterministic) and `vision` (prompt, JSON extraction, repair prompt).
* `mastercad.agent` — provider-agnostic LLM layer and the bounded repair loop.
* `mastercad.backends` — `cadquery` and `solidworks`. To add your own, see [docs/adding-a-backend.md](docs/adding-a-backend.md).

## Roadmap

- [x] IR schema v1, DXF parser, CadQuery backend, CLI, CI
- [x] SolidWorks COM backend (mock-tested), Gemini / Claude providers, repair loop
- [x] Verify the SolidWorks backend on SolidWorks 2025
- [ ] Verify on more SolidWorks versions / non-standard templates; make variable edits drive the model
- [x] Linear DIMENSION entities → named parameters
- [ ] Tolerances in the IR
- [ ] Blind pockets, fillets, chamfers, hole / thread features, linear and circular patterns
- [ ] Multi-view DXF (thickness from the side view)
- [ ] Benchmark set of real drawings with reference models and accuracy metrics
- [ ] FreeCAD backend; web demo

Good first contributions are listed in [GOOD_FIRST_ISSUES.md](GOOD_FIRST_ISSUES.md).

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). To report a security problem, see [SECURITY.md](SECURITY.md).

## O'zbekcha

**MasterCAD AI** — 2D muhandislik chizmasidan (DXF, PDF yoki rasm) parametrik 3D model yaratadigan ochiq kodli
vosita. DXF fayllar sun'iy intellektsiz, to'g'ridan-to'g'ri o'qiladi. PDF va rasmlarni esa vision LLM (Gemini yoki
Claude) o'qiydi. Natija CadQuery'da (istalgan OS, STEP/STL) yoki SolidWorks'da (Windows) quriladi va o'lchamlar
parametr sifatida saqlanadi.

```bash
pip install -e ".[cadquery]"
mastercad convert examples/flange.dxf -o flange.step
```

API kalitlar faqat `.env` faylida saqlanadi (`.env.example` dan nusxa oling) va kodga yozilmaydi.
Muallif: Asilbek, Navoiy davlat konchilik va texnologiyalar universiteti talabasi. Loyiha
"Eng innovatsion g'oya" respublika tanloviga topshirilgan.

## License

[MIT](LICENSE) © 2026 Asilbek and MasterCAD AI contributors
