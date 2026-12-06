# Write pytest feature test suite (v1)

Given a feature specification (`instruction.md`), write `tests/test_feature.py` with **8–15 focused pytest tests** exercising the public API using `click.testing.CliRunner`.

## Rules
1. Return ONLY valid Python source code for `tests/test_feature.py` (no markdown fences).
2. Write 8–15 independent `test_*` functions (or parametrized cases with clear assertions).
3. Cover:
   - Happy path CLI invocation
   - Direct Python API / type construction / validation
   - Every numbered behaviour rule in `instruction.md`
   - Every documented edge case
   - Exact exception types and error message substrings
   - Interactions with existing click features (`envvar`, `default`, `multiple`, `--help`, nested groups, etc.)
4. Test strictly through public click APIs (`click.*`, `CliRunner().invoke(...)`). Never import or assert private helper names.
5. Ensure no network calls, no sleep/timing flakiness, and zero warnings (`pytest` runs with `-W error` via click's `pyproject.toml`).
6. Ensure every test fails against unmodified click at `base_commit` and passes when the feature is implemented.
