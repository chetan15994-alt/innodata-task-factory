# Innodata Task Factory report

Target repository: `pallets/click` at tag `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
Harbor version: `0.25.0`.
Baseline click pytest suite (in container): 2434 passed, 24 skipped, 1 xfailed.

## Validation summary

Tasks passed: **5/5** | Overall mutation kill rate: **94.7%** (107/113) | Cross-task isolation passed: **True**.

| Task ID | Changed lines | Feature tests | Nop | Oracle (x3) | Kill rate | Repairs | Build (s) | Run (s) |
|---|---|---|---|---|---|---|---|---|
| `click-command-aliases` | +94/-6 | 8 | 0.0 | 1.0, 1.0, 1.0 | 96.0% (24/25) | 0 | 0.06 | 53.54 |
| `click-duration-param-type` | +131/-0 | 8 | 0.0 | 1.0, 1.0, 1.0 | 88.0% (22/25) | 0 | 0.06 | 46.03 |
| `click-key-value-param-type` | +121/-2 | 10 | 0.0 | 1.0, 1.0, 1.0 | 96.0% (24/25) | 0 | 0.06 | 48.5 |
| `click-mutually-exclusive-options` | +94/-0 | 7 | 0.0 | 1.0, 1.0, 1.0 | 96.0% (24/25) | 0 | 0.07 | 50.45 |
| `click-option-help-sections` | +24/-5 | 8 | 0.0 | 1.0, 1.0, 1.0 | 100.0% (13/13) | 0 | 0.07 | 46.31 |

## Rejected candidates

| Candidate | Stage | Reason |
|---|---|---|
| `click-choice-aliases` | `select` | Symbol click.Choice already exported at base_commit; Upstream symbol collision at HEAD: HEAD:src/click/types.py:342:class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]): |
| `click-custom-version-option` | `select` | Symbol click.custom_version_option already exported at base_commit; Upstream symbol collision at HEAD: HEAD:src/click/decorators.py:559:def custom_version_option( |
| `click-parameter-spec` | `select` | Upstream symbol collision at origin/main: origin/main:src/click/core.py:2558:    def spec(self) -> str: |
