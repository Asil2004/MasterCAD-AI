"""Backend interface: IR Part → CAD model → exported files."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from mastercad.core.ir import Part


@dataclass
class FeatureError:
    feature_id: str
    message: str

    def __str__(self) -> str:
        return f"{self.feature_id}: {self.message}"


@dataclass
class BuildResult:
    ok: bool
    volume_mm3: float = 0.0
    bbox_mm: tuple[float, float, float] | None = None
    errors: list[FeatureError] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)

    def summary(self) -> str:
        bb = "x".join(f"{v:.1f}" for v in self.bbox_mm) if self.bbox_mm else "-"
        state = "OK" if self.ok else "FAILED"
        lines = [f"{state}: volume {self.volume_mm3:.1f} mm3, bbox {bb} mm"]
        lines += [f"  error {e}" for e in self.errors]
        lines += [f"  wrote {o}" for o in self.outputs]
        return "\n".join(lines)


class Backend(ABC):
    name: str = "base"
    export_formats: tuple[str, ...] = ()

    @abstractmethod
    def build(self, part: Part) -> BuildResult:
        """Build every feature; failing features are reported, not raised."""

    @abstractmethod
    def export(self, path: str | Path) -> str:
        """Export the last built model; the format follows the file extension."""

    def check_format(self, path: str | Path) -> str:
        ext = Path(path).suffix.lower().lstrip(".")
        if ext not in self.export_formats:
            raise ValueError(f"{self.name} backend cannot export .{ext}; supported: {self.export_formats}")
        return ext


def get_backend(name: str, **kwargs) -> Backend:
    name = name.lower()
    if name in ("cadquery", "cq"):
        from mastercad.backends.cadquery_backend import CadQueryBackend

        return CadQueryBackend(**kwargs)
    if name in ("solidworks", "sw"):
        from mastercad.backends.solidworks_backend import SolidWorksBackend

        return SolidWorksBackend(**kwargs)
    raise ValueError(f"unknown backend {name!r} (choose: cadquery, solidworks)")
