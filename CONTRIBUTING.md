# Contributing to MasterCAD AI

Thanks for helping! Every contribution counts — bug reports, example drawings, docs, translations and code.

## Getting started

```bash
git clone https://github.com/Asil2004/MasterCAD-AI
cd MasterCAD-AI
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[cadquery,dev]"
pytest
ruff check .
```

You do **not** need SolidWorks or any API key: the SolidWorks backend is tested with a fake COM object
(`tests/fake_solidworks.py`) and LLM features with `MockProvider`.

New here? Pick a task from [GOOD_FIRST_ISSUES.md](GOOD_FIRST_ISSUES.md).

## Workflow

1. Open (or comment on) an issue first for anything bigger than a small fix, so we can agree on the approach.
2. Create a branch: `git checkout -b fix/arc-direction`.
3. Write tests together with the code. Bug fixes need a test that fails without the fix.
4. Run `pytest` and `ruff check .` locally; CI runs the same.
5. Open a pull request and fill in the template.

## Code style

* Python 3.10+, type hints on public functions, line length 120 (ruff enforces style and import order).
* Keep heavy or platform-specific imports (CadQuery, pywin32, LLM SDKs) **lazy**, inside the function or
  module that needs them, so `import mastercad` stays light.
* Backends report per-feature errors instead of raising (see [docs/adding-a-backend.md](docs/adding-a-backend.md)).
* Changes to the IR need an update of `docs/ir-schema.md` and `docs/schema.json` (`mastercad schema > docs/schema.json`).

## Adding an example drawing

Put the DXF in `examples/` (or add it to `examples/make_examples.py`), generate the outputs with
`mastercad convert examples/NAME.dxf -o examples/output/NAME.step -o examples/output/NAME.stl --ir-out examples/output/NAME.json`,
and add a volume check to `tests/test_cadquery_backend.py`. Only add drawings you have the right to share.

## Secrets

Never commit API keys, `.env` files or private drawings. Keys are read from environment variables only.

## Commit messages

Short imperative subject (`Fix arc direction for mirrored OCS`), body explaining *why* when it is not obvious.

## License

By contributing you agree that your contribution is licensed under the [MIT License](LICENSE).
