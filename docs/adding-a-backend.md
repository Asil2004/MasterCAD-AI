# Adding a new CAD backend

A backend turns an IR `Part` into a model in some CAD system. Two exist today:
`cadquery_backend.py` (reference implementation) and `solidworks_backend.py` (COM).

## 1. Implement the interface

```python
# src/mastercad/backends/freecad_backend.py
from mastercad.backends.base import Backend, BuildResult, FeatureError
from mastercad.core.ir import Part, Extrude, Revolve


class FreeCADBackend(Backend):
    name = "freecad"
    export_formats = ("step", "fcstd")

    def build(self, part: Part) -> BuildResult:
        errors = []
        for f in part.features:
            try:
                ...  # create sketch from f.sketch.loops, then the feature
            except Exception as exc:  # report, don't raise
                errors.append(FeatureError(f.id, str(exc)))
        return BuildResult(ok=not errors, volume_mm3=..., bbox_mm=..., errors=errors)

    def export(self, path):
        self.check_format(path)
        ...
        return str(path)
```

Rules that keep the agent loop useful:

* **Never raise from `build`** for a single bad feature — append a `FeatureError` with a precise message and go on.
  The agent sends these messages back to the LLM.
* Resolve numbers with `part.resolve(value)` so `"$parameter"` references work.
* Report `volume_mm3` and `bbox_mm`; tests and the agent compare them.
* Import heavy or platform-specific libraries lazily, inside the module, with a helpful `ImportError`.

## 2. Register it

Add a branch to `get_backend()` in `src/mastercad/backends/base.py`, an optional dependency in `pyproject.toml`,
and the name to the CLI `--backend` choices in `src/mastercad/cli.py`.

## 3. Test it

* If the CAD system can run in CI, reuse the volume checks from `tests/test_cadquery_backend.py`
  (the analytic volumes of the examples are there).
* If it cannot (commercial, GUI-only), follow `tests/fake_solidworks.py`: inject a fake application object that
  records calls, and assert on the calls and their arguments.

## 4. Document it

Add a row to the feature table in `README.md` with an honest status (works / mock-tested / planned).
