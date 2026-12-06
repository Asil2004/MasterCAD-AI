"""The drawing agent: parse → validate → build → check → repair (bounded)."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from mastercad.agent.providers import Attachment, LLMProvider
from mastercad.backends.base import Backend, BuildResult, FeatureError
from mastercad.core.ir import Part
from mastercad.parsers import vision

VISION_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}


@dataclass
class AgentRun:
    part: Part | None
    result: BuildResult
    attempts: int = 0
    log: list[str] = field(default_factory=list)


def _rank(res: BuildResult) -> tuple:
    return (res.ok, -len(res.errors), res.volume_mm3)


class DrawingAgent:
    def __init__(self, backend: Backend, provider: LLMProvider | None = None, max_attempts: int = 3,
                 thickness: float | None = None, layer: str | None = None,
                 log: Callable[[str], None] | None = None) -> None:
        self.backend = backend
        self.provider = provider
        self.max_attempts = max(1, max_attempts)
        self.thickness = thickness
        self.layer = layer
        self._log = log or (lambda m: None)

    def run(self, drawing: str | Path) -> AgentRun:
        path = Path(drawing)
        suffix = path.suffix.lower()
        if suffix == ".dxf":
            from mastercad.parsers.dxf import parse_dxf

            part = parse_dxf(path, thickness=self.thickness, layer=self.layer)
            return self._deterministic(part, "parsed DXF without LLM")
        if suffix == ".json":
            return self._deterministic(Part.from_json(path.read_text(encoding="utf-8")), "loaded IR JSON")
        if suffix in VISION_SUFFIXES:
            return self._vision(path)
        raise ValueError(f"unsupported input {path.name}: use .dxf, .json, .pdf, .png or .jpg")

    def _deterministic(self, part: Part, how: str) -> AgentRun:
        log = [how]
        log += [f"note: {n}" for n in part.notes]
        res = self.backend.build(part)
        log.append(res.summary())
        for m in log:
            self._log(m)
        return AgentRun(part=part, result=res, attempts=1, log=log)

    def _vision(self, path: Path) -> AgentRun:
        if self.provider is None:
            raise RuntimeError("an LLM provider is required for PDF/image drawings (use --provider)")
        att = [Attachment.from_file(path)]
        log: list[str] = []
        best: AgentRun | None = None
        prompt = vision.build_prompt()
        previous = ""
        for attempt in range(1, self.max_attempts + 1):
            answer = self.provider.generate(prompt, att)
            try:
                part = vision.parse_answer(answer, source=f"vision:{path.name}")
            except Exception as exc:  # noqa: BLE001 - invalid JSON or schema errors are repairable
                errs = vision.format_validation_error(exc)
                self._note(log, f"attempt {attempt}: invalid IR\n{errs}")
                res = BuildResult(ok=False, errors=[FeatureError("ir", errs)])
                run = AgentRun(part=None, result=res, attempts=attempt, log=log)
                previous = answer
            else:
                res = self.backend.build(part)
                self._note(log, f"attempt {attempt}: {res.summary()}")
                run = AgentRun(part=part, result=res, attempts=attempt, log=log)
                previous = part.to_json()
                errs = "\n".join(f"- {e}" for e in res.errors)
            if best is None or _rank(run.result) > _rank(best.result):
                best = run
            if run.result.ok:
                break
            prompt = vision.build_prompt() + "\n\n" + vision.REPAIR.format(errors=errs, previous=previous)
        assert best is not None
        best.attempts = attempt
        if best.part is not None and best.result is not run.result:
            best.result = self.backend.build(best.part)  # rebuild the best IR so export matches it
        return best

    def _note(self, log: list[str], msg: str) -> None:
        log.append(msg)
        self._log(msg)
