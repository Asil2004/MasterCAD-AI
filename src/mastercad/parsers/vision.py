"""PDF / image drawings → IR through a vision LLM."""
from __future__ import annotations

import json
import re

from pydantic import ValidationError

from mastercad.core.ir import Part, json_schema

PROMPT = """You are a mechanical design engineer. Read the attached 2D engineering drawing and describe
the part as JSON that matches the JSON Schema below. Rules:
- Units are millimetres, angles degrees. Use the dimensions written on the drawing, never guess scale.
- Put every important dimension into "parameters" (snake_case names, e.g. "thickness", "hole_d")
  and reference them from features as "$name" where the schema allows a number or string.
- First feature must add material. Prismatic parts: extrude the main outline on plane "XY",
  then add "cut" extrudes for holes and pockets ("distance": "through" for through holes).
- Turned parts (shafts, bushings): one "revolve" of the half profile on plane "XY", axis along X
  (axis_start [0,0], axis_end [1,0]); profile points have y >= 0.
- Cutting tools (counterbores/zenkers, drills, reamers): read ALL enlarged detail and section views
  (e.g. G-G, A 2:1, B 2:1). Use "helical_flutes" (with count, helix_angle, pitch_mm, land_width,
  primary_relief_deg, secondary_relief_deg, root_fillet_r, runout), "morse_tang" (flat tang with
  shoulder_radius R6, end_radius R1.6, end_angle_deg 8), and "center_holes" (GOST 14034-74 Form A/B).
- Every loop must be closed: each entity starts where the previous one ends.
- Answer with JSON only, no prose and no markdown fences.

JSON Schema:
{schema}
"""

REPAIR = """Your previous JSON had problems:
{errors}

Previous JSON:
{previous}

Return the corrected JSON only."""


def extract_json(text: str) -> dict:
    """Pull the first JSON object out of an LLM answer (tolerates ``` fences and prose)."""
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    if not raw:
        raise ValueError("the model answer contains no JSON object")
    return json.loads(raw)


def build_prompt() -> str:
    return PROMPT.format(schema=json.dumps(json_schema(), separators=(",", ":")))


def parse_answer(text: str, source: str = "") -> Part:
    data = extract_json(text)
    data.setdefault("source", source or None)
    return Part.model_validate(data)


def format_validation_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "\n".join(f"- {'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:20])
    return f"- {exc}"
