# CLAUDE.md — mastercad-ai (Public Repo Agent Sync)

This repository (`https://github.com/Asil2004/MasterCAD-AI.git`) is maintained by both **Claude** and **Antigravity**.

## Mandatory Two-Way Sync Rule
1. **Before editing:** Read `PROGRESS.md` and `git log -n 5` (and `../MasterCAD_AI/TUZATISHLAR.md` when porting features from the desktop app).
2. **After every change:** Update `PROGRESS.md` with the date, agent name (`Claude` or `Antigravity`), files changed, summary of changes, and `ruff` + `pytest` results before pushing.
3. **CI Gate:** Always run `ruff check src tests` and `pytest -v` before committing.
