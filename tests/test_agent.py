import json

import pytest

from fake_solidworks import FakeSldWorks
from mastercad.agent import DrawingAgent, MockProvider, get_provider
from mastercad.agent.providers import Attachment, ClaudeProvider, GeminiProvider, _key, load_dotenv
from mastercad.backends.solidworks_backend import SolidWorksBackend
from mastercad.parsers.vision import extract_json, parse_answer

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16


@pytest.fixture
def drawing(tmp_path):
    p = tmp_path / "drawing.png"
    p.write_bytes(PNG)
    return p


def sw():
    return SolidWorksBackend(app=FakeSldWorks())


def test_vision_first_try(drawing, plate_json):
    provider = MockProvider(plate_json)
    run = DrawingAgent(sw(), provider=provider).run(drawing)
    assert run.result.ok and run.attempts == 1
    assert run.part.source == "vision:drawing.png"
    prompt, n_att = provider.calls[0]
    assert n_att == 1 and '"features"' in prompt


def test_vision_repairs_invalid_json(drawing, plate_json):
    bad = json.loads(plate_json)
    bad["features"][0]["distance"] = "$missing"
    provider = MockProvider([json.dumps(bad), plate_json])
    run = DrawingAgent(sw(), provider=provider).run(drawing)
    assert run.result.ok and run.attempts == 2
    second_prompt = provider.calls[1][0]
    assert "unknown parameter" in second_prompt and "Previous JSON" in second_prompt


def test_vision_repairs_build_errors(drawing, plate_json):
    app = FakeSldWorks(fail={2})  # the hole cut fails on the first build
    provider = MockProvider([plate_json, plate_json])
    run = DrawingAgent(SolidWorksBackend(app=app), provider=provider, max_attempts=2).run(drawing)
    assert run.attempts == 2
    assert "hole" in provider.calls[1][0]


def test_vision_gives_up_and_keeps_best(drawing):
    provider = MockProvider(["no json here"])
    run = DrawingAgent(sw(), provider=provider, max_attempts=2).run(drawing)
    assert not run.result.ok and run.part is None and run.attempts == 2


def test_vision_needs_provider(drawing):
    with pytest.raises(RuntimeError, match="provider"):
        DrawingAgent(sw()).run(drawing)


def test_unsupported_input(tmp_path):
    with pytest.raises(ValueError, match="unsupported"):
        DrawingAgent(sw()).run(tmp_path / "x.dwg")


def test_json_input(tmp_path, plate_json):
    p = tmp_path / "plate.json"
    p.write_text(plate_json)
    assert DrawingAgent(sw()).run(p).result.ok


def test_extract_json_variants(plate_json):
    assert extract_json("```json\n" + plate_json + "\n```")["name"] == "plate"
    assert extract_json("Here you go: " + plate_json + " done")["name"] == "plate"
    with pytest.raises(ValueError):
        extract_json("nothing")
    assert parse_answer(plate_json, source="x").source == "x"


def test_attachment_types(tmp_path):
    p = tmp_path / "a.pdf"
    p.write_bytes(b"%PDF")
    assert Attachment.from_file(p).mime_type == "application/pdf"
    with pytest.raises(ValueError):
        Attachment.from_file(tmp_path / "a.bmp")


def test_get_provider_and_keys(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert isinstance(get_provider("gemini"), GeminiProvider)
    assert isinstance(get_provider("claude", model="m"), ClaudeProvider)
    with pytest.raises(ValueError):
        get_provider("nope")
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        _key("GEMINI_API_KEY", "GOOGLE_API_KEY")


def test_dotenv(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("# comment\nMASTERCAD_TEST_X='abc'\nMASTERCAD_LLM_PROVIDER=mock\n")
    monkeypatch.delenv("MASTERCAD_TEST_X", raising=False)
    monkeypatch.setenv("MASTERCAD_LLM_PROVIDER", "claude")
    load_dotenv(env)
    import os

    assert os.environ["MASTERCAD_TEST_X"] == "abc"
    assert os.environ["MASTERCAD_LLM_PROVIDER"] == "claude"  # existing env wins
    monkeypatch.delenv("MASTERCAD_TEST_X")


def test_mock_provider_from_env(monkeypatch, tmp_path, plate_json):
    f = tmp_path / "answer.json"
    f.write_text(plate_json)
    monkeypatch.setenv("MASTERCAD_MOCK_RESPONSE", str(f))
    assert "plate" in MockProvider().generate("x")
    monkeypatch.setenv("MASTERCAD_MOCK_RESPONSE", "")
    with pytest.raises(RuntimeError):
        MockProvider().generate("x")


def test_mock_response_long_json_is_not_a_path(monkeypatch, plate_json):
    monkeypatch.setenv("MASTERCAD_MOCK_RESPONSE", plate_json * 20)  # longer than any file-name limit
    assert MockProvider().responses[0].startswith("{")
    monkeypatch.setenv("MASTERCAD_MOCK_RESPONSE", "x" * 5000)
    assert MockProvider().responses == ["x" * 5000]
