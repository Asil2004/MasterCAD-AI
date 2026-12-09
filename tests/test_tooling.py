"""Tests for cutting-tool IR features (HelicalFlutes, MorseTang, CenterHoles) and Gemini 4 Neon."""
from __future__ import annotations

from fake_solidworks import FakeSldWorks
from mastercad.agent.providers import DEFAULT_GEMINI_MODEL, RECOMMENDED_GEMINI_MODELS
from mastercad.backends.solidworks_backend import SolidWorksBackend
from mastercad.core.ir import CenterHoles, HelicalFlutes, Line, Loop, MorseTang, Part, Revolve, Sketch


def _zenker_part() -> Part:
    pts = [(0.0, 0.0), (0.0, 8.0), (4.0, 10.28), (85.0, 10.28), (85.0, 8.5), (100.0, 8.5),
           (100.0, 8.89), (164.0, 6.75), (180.0, 6.75), (180.0, 0.0)]
    ents = [Line(start=a, end=b) for a, b in zip(pts, pts[1:] + [pts[0]])]
    return Part(
        name="zenker_20_56",
        material="R6AM5 / 45X",
        parameters={"length": 180.0, "flute_len": 60.0, "tang_thick": 6.3},
        features=[
            Revolve(sketch=Sketch(plane="XY", loops=[Loop(entities=ents)])),
            MorseTang(thickness="$tang_thick", start_x=164.0, length=16.0, r_cone=6.75,
                      shoulder_radius=6.0, end_radius=1.6, end_angle_deg=8.0),
            HelicalFlutes(count=4, length="$flute_len", depth=7.78, r_outer=10.28,
                          helix_angle=20.0, pitch_mm=177.5, land_width=0.5, hand="right"),
            CenterHoles(form="B", d=1.6, ends="both", total_length="$length"),
        ],
    )


def test_default_gemini_model_is_neon():
    assert DEFAULT_GEMINI_MODEL == "gemini-4-neon"
    assert "gemini-4-neon" in RECOMMENDED_GEMINI_MODELS


def test_zenker_ir_roundtrip_and_parameters():
    part = _zenker_part()
    reloaded = Part.from_json(part.to_json())
    assert len(reloaded.features) == 4
    assert isinstance(reloaded.features[1], MorseTang)
    assert isinstance(reloaded.features[2], HelicalFlutes)
    assert isinstance(reloaded.features[3], CenterHoles)
    assert reloaded.resolve(reloaded.features[2].length) == 60.0


def test_solidworks_builds_zenker_with_flutes_runout_tang_and_center_holes():
    app = FakeSldWorks()
    sw = SolidWorksBackend(app=app)
    res = sw.build(_zenker_part())
    assert res.ok, res.errors
    calls = [c[0] for c in app._log]
    assert "fm.CreateDefinition" in calls
    assert "swp.SetTwistAngle" in calls
    assert "fm.InsertCutBlend" in calls  # smooth 3-section runout
    assert calls.count("fm.InsertCutBlend") == 4
    assert calls.count("fm.FeatureRevolve2") == 4  # main revolve + tang dome + 2 center holes
