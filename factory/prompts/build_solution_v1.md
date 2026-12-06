# Implement feature in pallets/click (v1)

Given a feature specification (`instruction.md`) and the current full contents of the target `src/click/*.py` files at click `base_commit`, output the **complete updated file contents** for only the files you modify.

## Rules
1. Output a JSON object mapping relative file paths (e.g. `"src/click/types.py"`) to their complete new UTF-8 file contents.
2. Preserve all existing public APIs, docstrings, comments, type annotations, and click coding conventions (`from __future__ import annotations`, `typing as t`, `gettext as _`, Python >= 3.10 compatibility).
3. Ensure zero `DeprecationWarning` or other warnings (click's pytest runs with `filterwarnings = ["error"]`).
4. Ensure all existing 2,434 click tests continue to pass without modification.
5. Keep changes minimal, clean, and well-structured (40–250 changed lines).
6. Do NOT generate diff syntax; emit full replacement file strings inside the JSON object.
