"""Tests for headless CuraEngine slicing (Ultimaker 2+ 1.75mm / Marlin) and USB port detection."""
from __future__ import annotations

from mastercad.backends.cura_slicer import build_cura_engine_cmd, detect_ultimaker_port


def test_build_cura_engine_cmd_ultimaker2_175_marlin(tmp_path):
    def_dir = tmp_path / "defs"
    ext_dir = tmp_path / "exts"
    def_dir.mkdir()
    ext_dir.mkdir()
    (ext_dir / "ultimaker2_plus_extruder_0.def.json").write_text("{}", encoding="utf-8")

    cmd, noz, bed = build_cura_engine_cmd(
        "CuraEngine",
        tmp_path / "part.stl",
        tmp_path / "part.gcode",
        def_dir=def_dir,
        ext_dir=ext_dir,
        material="PETG",
        filament_diameter=1.75,
    )
    assert (noz, bed) == (235, 75)
    assert "machine_gcode_flavor=Marlin" in cmd
    assert "material_diameter=1.75" in cmd
    assert "roofing_layer_count=0" in cmd
    assert "flooring_layer_count=0" in cmd
    assert "material_print_temperature=235" in cmd
    assert "material_bed_temperature=75" in cmd


def test_detect_ultimaker_port_finds_mega2560_at_250000():
    ports = [
        ("COM3", "USB Serial Device", "USB VID:PID=1A86:7523"),
        ("COM28", "Arduino Mega 2560 (COM28)", "USB VID:PID=2341:0010 SER= LOCATION=1-4"),
    ]
    assert detect_ultimaker_port(ports) == ("COM28", 250000)
    assert detect_ultimaker_port([("COM3", "Other", "USB VID:PID=0000:0000")]) is None
