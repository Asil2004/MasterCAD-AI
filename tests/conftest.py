from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture
def examples() -> Path:
    return EXAMPLES


@pytest.fixture
def plate_json() -> str:
    """A 100 x 50 x 10 plate with one Ø10 through hole, as IR JSON."""
    return """{
      "name": "plate",
      "parameters": {"thickness": 10, "hole_r": 5},
      "features": [
        {"type": "extrude", "id": "base", "distance": "$thickness",
         "sketch": {"plane": "XY", "loops": [{"entities": [
            {"type": "line", "start": [0, 0], "end": [100, 0]},
            {"type": "line", "start": [100, 0], "end": [100, 50]},
            {"type": "line", "start": [100, 50], "end": [0, 50]},
            {"type": "line", "start": [0, 50], "end": [0, 0]}]}]}},
        {"type": "extrude", "id": "hole", "operation": "cut", "distance": "through",
         "sketch": {"plane": "XY", "loops": [{"entities": [
            {"type": "circle", "center": [50, 25], "radius": 5}]}]}}
      ]
    }"""
