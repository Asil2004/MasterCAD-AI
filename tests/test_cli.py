import json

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
