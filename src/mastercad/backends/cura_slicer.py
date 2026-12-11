"""Headless CuraEngine 5.x slicing for Ultimaker 2+ (1.75 mm / Marlin) and USB port detection."""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

FILAMENT_TEMPS: dict[str, tuple[int, int]] = {
    "PLA": (205, 60),
    "PETG": (235, 75),
    "ABS": (245, 95),
    "TPU": (220, 50),
    "ASA": (250, 100),
}


@dataclass
class SliceResult:
    ok: bool
    gcode_path: str
    size_bytes: int
    print_time: str
    filament_mm3: int
    nozzle_temp: int
    bed_temp: int
    filament_diameter: float


def find_cura_engine() -> str | None:
    """Locate CuraEngine executable on Windows, Linux, or macOS."""
    which = shutil.which("CuraEngine")
    if which:
        return which
    candidates = sorted(glob.glob(r"C:\Program Files\UltiMaker Cura*\CuraEngine.exe"), reverse=True)
    for cand in candidates:
        if os.path.exists(cand):
            return cand
    return None


def detect_ultimaker_port(ports: Iterable[tuple[str, str, str]]) -> tuple[str, int] | None:
    """Given iterable of (device, description, hwid), return (device, 250000) for Ultimaker 2+ (ATmega2560)."""
    for device, desc, hwid in ports:
        d_low = (desc or "").lower()
        if "2341:0010" in (hwid or "").upper() or "arduino mega" in d_low or "ultimaker" in d_low:
            return (device, 250000)
    return None


def build_cura_engine_cmd(
    engine: str,
    stl_path: str | Path,
    output_gcode_path: str | Path,
    *,
    def_dir: str | Path,
    ext_dir: str | Path,
    material: str = "PLA",
    filament_diameter: float = 1.75,
    layer_height: float = 0.2,
    infill: int = 20,
    printer_def: str = "ultimaker2_plus.def.json",
    extruder_def: str = "ultimaker2_plus_extruder_0.def.json",
) -> tuple[list[str], int, int]:
    """Build CuraEngine 5.x CLI args for Ultimaker 2+ (Marlin flavor, 1.75 mm filament)."""
    nozzle_t, bed_t = FILAMENT_TEMPS.get(material.upper(), FILAMENT_TEMPS["PLA"])
    p_def = Path(def_dir) / printer_def
    e_def = Path(ext_dir) / extruder_def
    cmd = [
        engine, "slice",
        "-j", str(p_def),
        "-s", "machine_gcode_flavor=Marlin",
        "-s", "roofing_layer_count=0",
        "-s", "flooring_layer_count=0",
        "-s", f"layer_height={layer_height}",
        "-s", "adhesion_type=brim",
        "-s", "center_object=true",
        "-s", f"material_bed_temperature={bed_t}",
        "-s", f"material_bed_temperature_layer_0={bed_t}",
        "-e0",
    ]
    if e_def.is_file():
        cmd += ["-j", str(e_def)]
    cmd += [
        "-s", f"material_diameter={filament_diameter}",
        "-s", f"material_print_temperature={nozzle_t}",
        "-s", f"material_print_temperature_layer_0={nozzle_t}",
        "-s", f"infill_sparse_density={infill}",
        "-s", "roofing_layer_count=0",
        "-s", "flooring_layer_count=0",
        "-l", str(Path(stl_path).resolve()),
        "-o", str(Path(output_gcode_path).resolve()),
    ]
    return cmd, nozzle_t, bed_t


def slice_stl(
    stl_path: str | Path,
    output_gcode_path: str | Path,
    *,
    material: str = "PLA",
    filament_diameter: float = 1.75,
    layer_height: float = 0.2,
    infill: int = 20,
    engine: str | None = None,
) -> SliceResult:
    """Slice an STL file into Marlin G-code using CuraEngine."""
    exe = engine or find_cura_engine()
    if not exe:
        raise FileNotFoundError("CuraEngine not found (install UltiMaker Cura 5.x or add CuraEngine to PATH)")
    stl = Path(stl_path)
    if not stl.is_file():
        raise FileNotFoundError(f"STL file not found: {stl}")

    cura_root = Path(exe).resolve().parent
    def_dir = cura_root / "share" / "cura" / "resources" / "definitions"
    ext_dir = cura_root / "share" / "cura" / "resources" / "extruders"
    out = Path(output_gcode_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    cmd, nozzle_t, bed_t = build_cura_engine_cmd(
        exe, stl, out, def_dir=def_dir, ext_dir=ext_dir,
        material=material, filament_diameter=filament_diameter,
        layer_height=layer_height, infill=infill,
    )
    env = os.environ.copy()
    env["CURA_ENGINE_SEARCH_PATH"] = f"{def_dir}{os.pathsep}{ext_dir}"
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120, check=False)
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size < 100:
        tail = "\n".join(combined.strip().splitlines()[-8:])
        raise RuntimeError(f"CuraEngine failed (exit {proc.returncode}): {tail}")

    m_time = re.search(r"Print time \(hr\|min\|s\):\s*([^\r\n]+)", combined)
    m_fil = re.search(r"Filament \(mm\^3\):\s*(\d+)", combined)
    return SliceResult(
        ok=True,
        gcode_path=str(out),
        size_bytes=out.stat().st_size,
        print_time=m_time.group(1).strip() if m_time else "unknown",
        filament_mm3=int(m_fil.group(1)) if m_fil else 0,
        nozzle_temp=nozzle_t,
        bed_temp=bed_t,
        filament_diameter=filament_diameter,
    )
