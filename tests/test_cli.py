import json
import math
import struct

import pytest

from mastercad.cli import main


def test_schema(capsys):
    assert main(["schema"]) == 0
    assert json.loads(capsys.readouterr().out)["title"] == "Part"


def test_parse_to_file(examples, tmp_path):
    out = tmp_path / "flange.json"
    assert main(["parse", str(examples / "flange.dxf"), "-o", str(out)]) == 0
    assert json.loads(out.read_text())["parameters"]["thickness"] == 12


def test_parse_stdout(examples, capsys):
    assert main(["parse", str(examples / "shaft.dxf")]) == 0
    assert '"revolve"' in capsys.readouterr().out


def test_missing_input(tmp_path):
    assert main(["convert", str(tmp_path / "none.dxf")]) == 2


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert "mastercad-ai" in capsys.readouterr().out


def test_convert_cadquery(examples, tmp_path):
    pytest.importorskip("cadquery")
    step = tmp_path / "bracket.step"
    ir = tmp_path / "sub" / "bracket.json"
    code = main(["convert", str(examples / "bracket.dxf"), "-o", str(step), "--ir-out", str(ir)])
    assert code == 0
    assert step.stat().st_size > 1000 and ir.is_file()


def test_convert_inches_keeps_the_physical_size(tmp_path, plate_json):
    cq = pytest.importorskip("cadquery")
    src = tmp_path / "plate.json"
    src.write_text(plate_json)
    step, mesh = tmp_path / "plate.stp", tmp_path / "plate.stl"
    # Export the mesh first so scaling the original model would also break STEP.
    assert main(["convert", str(src), "--units", "inch", "-o", str(mesh), "-o", str(step)]) == 0

    assert "CONVERSION_BASED_UNIT('INCH'" in step.read_text()
    box = cq.importers.importStep(str(step)).val().BoundingBox()
    assert (box.xlen, box.ylen, box.zlen) == pytest.approx((100, 50, 10), abs=1e-4)

    # Binary STL has no unit field. Measure the vertices in the file itself.
    triangles = struct.iter_unpack("<12fH", mesh.read_bytes()[84:])
    vertices = [t[i : i + 3] for t in triangles for i in (3, 6, 9)]
    spans = [max(axis) - min(axis) for axis in zip(*vertices)]
    assert [v * 25.4 for v in spans] == pytest.approx([100, 50, 10], abs=1e-4)

    # The next conversion in this process still defaults to millimetres.
    default = tmp_path / "default.step"
    assert main(["convert", str(src), "-o", str(default)]) == 0
    assert "CONVERSION_BASED_UNIT('INCH'" not in default.read_text()
    assert cq.importers.importStep(str(default)).val().Volume() == pytest.approx(100 * 50 * 10 - 250 * math.pi)


def test_inch_output_rejects_unsupported_targets_before_writing(examples, tmp_path, capsys):
    args = ["convert", str(examples / "bracket.dxf"), "--units", "inch"]
    first = tmp_path / "first.step"
    assert main([*args, "-o", str(first), "-o", str(tmp_path / "part.brep")]) == 2
    assert not first.exists()
    assert main([*args, "--backend", "solidworks", "-o", str(tmp_path / "part.sldprt")]) == 2
    assert "--units" in capsys.readouterr().err


def test_convert_image_with_mock(tmp_path, monkeypatch, plate_json):
    pytest.importorskip("cadquery")
    img = tmp_path / "drawing.png"
    img.write_bytes(b"\x89PNG")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MASTERCAD_MOCK_RESPONSE", plate_json)
    out = tmp_path / "plate.step"
    assert main(["convert", str(img), "--provider", "mock", "-o", str(out)]) == 0
    assert out.is_file()


def test_parse_layer_filter(examples, tmp_path, capsys):
    # NOTES holds only texts -> no profile; OUTLINE holds the part
    from mastercad.parsers.dxf import DXFParseError

    with pytest.raises(DXFParseError):
        main(["parse", str(examples / "flange.dxf"), "--layer", "NOTES"])
    assert main(["parse", str(examples / "flange.dxf"), "--layer", "OUTLINE"]) == 0
