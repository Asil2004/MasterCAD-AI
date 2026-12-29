"""Command line interface: ``mastercad convert drawing.dxf --backend cadquery -o model.step``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mastercad import __version__


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mastercad", description="2D drawing → parametric 3D model")
    p.add_argument("--version", action="version", version=f"mastercad-ai {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    c = sub.add_parser("convert", help="convert a drawing (.dxf, .json IR, .pdf/.png/.jpg) to a 3D model")
    c.add_argument("input", help="drawing file")
    c.add_argument("-o", "--output", action="append", default=[],
                   help="output file(s); format from extension (.step, .stl, .brep, .sldprt). Repeatable.")
    c.add_argument("--backend", default="cadquery", choices=["cadquery", "solidworks"])
    c.add_argument("--units", choices=["mm", "inch"], default="mm",
                   help="CadQuery STEP/STL output units (default: mm). Drawing dimensions stay in mm.")
    c.add_argument("--thickness", type=float, help="extrusion depth (mm) when the DXF has no THICKNESS=…")
    c.add_argument("--layer", help="DXF: use only entities on this layer (e.g. one view)")
    c.add_argument("--provider", help="LLM for PDF/images: gemini, claude, mock (default from .env)")
    c.add_argument("--model", help="LLM model name override")
    c.add_argument("--attempts", type=int, default=3, help="max LLM repair attempts (default 3)")
    c.add_argument("--ir-out", help="also save the intermediate model (JSON)")

    s = sub.add_parser("parse", help="DXF → intermediate model JSON (no CAD kernel needed)")
    s.add_argument("input")
    s.add_argument("-o", "--output", help="JSON file (default: stdout)")
    s.add_argument("--thickness", type=float)
    s.add_argument("--layer")

    sub.add_parser("schema", help="print the JSON Schema of the intermediate model")

    sl = sub.add_parser("slice", help="slice an STL file into Marlin G-code (Ultimaker 2+, 1.75 mm) via CuraEngine")
    sl.add_argument("input", help="input STL file")
    sl.add_argument("-o", "--output", help="output G-code path (default: <input>.gcode)")
    sl.add_argument("--material", default="PLA", choices=["PLA", "PETG", "ABS", "TPU", "ASA"])
    sl.add_argument("--filament", type=float, default=1.75, help="filament diameter in mm (default: 1.75)")
    sl.add_argument("--layer-height", type=float, default=0.2, help="layer height in mm (default: 0.2)")
    sl.add_argument("--infill", type=int, default=20, help="infill density %% (default: 20)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "schema":
        from mastercad.core.ir import json_schema

        print(json.dumps(json_schema(), indent=2))
        return 0
    if args.command == "parse":
        from mastercad.parsers.dxf import parse_dxf

        part = parse_dxf(args.input, thickness=args.thickness, layer=args.layer)
        text = part.to_json()
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
            print(f"wrote {args.output}")
        else:
            print(text)
        return 0
    if args.command == "slice":
        from mastercad.backends.cura_slicer import slice_stl

        out = args.output or str(Path(args.input).with_suffix(".gcode"))
        res = slice_stl(
            args.input, out,
            material=args.material, filament_diameter=args.filament,
            layer_height=args.layer_height, infill=args.infill,
        )
        print(
            f"wrote {res.gcode_path} ({res.print_time}, "
            f"{res.nozzle_temp}C/{res.bed_temp}C, {res.filament_diameter}mm)"
        )
        return 0
    return _convert(args)


def _convert(args) -> int:
    from mastercad.agent.loop import VISION_SUFFIXES, DrawingAgent
    from mastercad.backends import get_backend

    src = Path(args.input)
    if not src.is_file():
        print(f"error: {src} not found", file=sys.stderr)
        return 2
    outputs = args.output or [str(src.with_suffix(".step"))]
    if args.units == "inch" and (
        args.backend != "cadquery" or any(Path(out).suffix.lower() not in {".step", ".stp", ".stl"} for out in outputs)
    ):
        print("error: --units inch requires CadQuery STEP or STL outputs", file=sys.stderr)
        return 2
    provider = None
    if src.suffix.lower() in VISION_SUFFIXES:
        from mastercad.agent.providers import get_provider

        provider = get_provider(args.provider, model=args.model)
    options = {"units": args.units} if args.backend == "cadquery" else {}
    backend = get_backend(args.backend, **options)
    agent = DrawingAgent(backend, provider=provider, max_attempts=args.attempts, thickness=args.thickness,
                         layer=args.layer, log=print)
    run = agent.run(src)
    if args.ir_out and run.part is not None:
        Path(args.ir_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.ir_out).write_text(run.part.to_json(), encoding="utf-8")
        print(f"wrote {args.ir_out}")
    if run.part is not None and run.result.volume_mm3 > 0:
        for out in outputs:
            print(f"wrote {backend.export(out)}")
    return 0 if run.result.ok else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
