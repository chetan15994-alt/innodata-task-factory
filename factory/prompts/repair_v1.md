# Repair failing task gate (v1)

A validation gate failed for a generated click feature task. Analyze the failure log alongside `instruction.md`, the current replacement files, and `tests/test_feature.py`, and return corrected artifacts.

## Rules
1. Return a JSON object with optional keys:
   - `"files"`: mapping of relative `src/click/...` path -> full replacement file content (only if solution code needs changes)
   - `"test_feature"`: full replacement string for `tests/test_feature.py` (only if tests need changes)
   - `"instruction"`: full replacement string for `instruction.md` (only if spec clarification is required)
   - `"diagnosis"`: 1–3 sentence explanation of the root cause and fix
2. Never relax assertions or weaken tests just to pass; fix genuine bugs in the solution or spec alignment mismatches in tests.
3. Keep all existing click tests passing with zero warnings.
