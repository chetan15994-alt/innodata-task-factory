# Validation report

All validation runs were executed inside Docker (`python:3.12-slim`) against `pallets/click` tag `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) using `harbor==0.25.0` (`out/report.json`).

## Validation matrix

| Task ID | G1 Build & Lint | G2 Nop (p2p / f2p) | G3 Oracle | G4 Flakiness (x3) | G5 Mutation Kill Rate | G6 Leak Check | G7 Cross-Task |
|---|---|---|---|---|---|---|---|
| `click-command-aliases` | PASS (0.06 s) | 0.0 (2434/2434 p2p, 0/8 f2p) | 1.0 (8/8 f2p) | 1.0 / 1.0 / 1.0 | 96.0% (24/25) | PASS | PASS |
| `click-duration-param-type` | PASS (0.06 s) | 0.0 (2434/2434 p2p, 0/27 f2p) | 1.0 (27/27 f2p) | 1.0 / 1.0 / 1.0 | 88.0% (22/25) | PASS | PASS |
| `click-key-value-param-type` | PASS (0.06 s) | 0.0 (2434/2434 p2p, 0/12 f2p) | 1.0 (12/12 f2p) | 1.0 / 1.0 / 1.0 | 96.0% (24/25) | PASS | PASS |
| `click-mutually-exclusive-options` | PASS (0.07 s) | 0.0 (2434/2434 p2p, 0/7 f2p) | 1.0 (7/7 f2p) | 1.0 / 1.0 / 1.0 | 96.0% (24/25) | PASS | PASS |
| `click-option-help-sections` | PASS (0.07 s) | 0.0 (2434/2434 p2p, 0/8 f2p) | 1.0 (8/8 f2p) | 1.0 / 1.0 / 1.0 | 100.0% (13/13) | PASS | PASS |

Note: `f2p` totals in the table reflect pytest testcase nodes (including parametrized expansions, e.g. 8 test functions in `click-duration-param-type` expand to 27 testcase executions).

## Mutation testing results and surviving mutants

Overall kill rate: **107 / 113 mutants killed (94.7%)** using deterministic sampling (`seed=42`, cap 25 per task) across 7 AST operators (`cmp_flip`, `bool_swap`, `negate_if`, `const_tweak`, `delete_raise`, `return_none`, `delete_branch`).

| Task ID | Generated | Tested | Killed | Kill rate | Survivors and analysis |
|---|---:|---:|---:|---:|---|
| `click-command-aliases` | 50 | 25 | 24 | 96.0% | `M04` (`src/click/core.py:1809`, `negate_if` on `if cmd_obj.name is not None` inside `Group.__init__`): only triggers when passing an unnamed `Command(None)` inside `Group(..., commands=[...])`; safe defensive check. Also note `M21` (`delete_branch` in `shell_completion.py:713`) caused an infinite loop and was killed by the 5 s subprocess timeout. |
| `click-duration-param-type` | 74 | 25 | 22 | 88.0% | `M13` (`src/click/types.py:577`, `bool_swap` `pos != len(raw) or not kwargs` -> `and`): triggers only on a single valid token followed by trailing punctuation without a second match. `M14` (`src/click/types.py:626`, `cmp_flip` `result < self.min` -> `<=`): occurs only on inputs equal to the exact inclusive `min` bound. `M22` (`src/click/types.py:556`, `delete_branch` on `if min is not None and not isinstance(min, timedelta):`): equivalent mutant because Python immediately raises `TypeError` on the subsequent `min < timedelta(0)` comparison. |
| `click-key-value-param-type` | 62 | 25 | 24 | 96.0% | `M01` (`src/click/core.py:2571`, `bool_swap` `self.multiple and isinstance(self.type, types.KeyValue)` -> `or` when `value is None`): differs only if `type_cast_value(ctx, None)` is invoked directly with `multiple=False`; CLI invocation passes `UNSET` through `process_value`. |
| `click-mutually-exclusive-options` | 53 | 25 | 24 | 96.0% | `M08` (`src/click/core.py:85`, `bool_swap` `isinstance(param, Option) and param.name` -> `or` when building valid target set): equivalent unless a user erroneously puts an `Argument` name in `exclusive_with` on a command that also defines a positional argument. |
| `click-option-help-sections` | 13 | 13 | 13 | 100.0% | None. All 13 mutants killed. |

## Cross-task isolation matrix (Gate G7)

Every row runs that task's `solution.patch` against every task's `tests/test_feature.py` (`fail_to_pass.json`) inside Docker:

| Solution \ Tests | `click-command-aliases` | `click-duration-param-type` | `click-key-value-param-type` | `click-mutually-exclusive-options` | `click-option-help-sections` |
|---|---:|---:|---:|---:|---:|
| `click-command-aliases` | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| `click-duration-param-type` | 0.00 | 1.00 | 0.00 | 0.00 | 0.00 |
| `click-key-value-param-type` | 0.00 | 0.00 | 1.00 | 0.00 | 0.00 |
| `click-mutually-exclusive-options` | 0.00 | 0.00 | 0.00 | 1.00 | 0.00 |
| `click-option-help-sections` | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 |

## Failures caught by the gates during development

### Stage 3 upstream rejections (`out/rejected/`)

- `click-custom-version-option`: rejected automatically because `click.custom_version_option` is already exported at `8.5.1` (`HEAD:src/click/decorators.py:559`).
- `click-parameter-spec`: rejected automatically because `Parameter.spec` landed after `8.5.1` on `origin/main` (`origin/main:src/click/core.py:2558`).
- `click-choice-aliases`: rejected automatically due to symbol collision on `click.Choice` (`HEAD:src/click/types.py:342`).

### Stage 5 failures caught and resolved before shipping

1. **`click-command-aliases` G3 regression (`test_info_dict.py` and `test_chained`)**: An initial implementation registered `Group.__init__(commands=...)` via `add_command` before `self.chain` was assigned and ran `_check_nested_chain(..., register=True)` on constructor-provided groups. The `pass_to_pass` gate failed both `test_info_dict.py` and `tests/test_shell_completion.py::test_chained` immediately. Moving constructor registration into `_register_command_entry` after `self.chain = chain` fixed all 2,434 baseline tests.
2. **`click-key-value-param-type` G3 partial failure (`0.9`)**: Omitted `multiple=True` options enter `Parameter.process_value` with `value is UNSET`, which previously bypassed `type_cast_value` and forced `value = ()`. Updating `process_value` and `value_is_missing` to emit and treat `{}` as missing resolved the tenth feature test (`1.0`).
3. **G5 initial kill rates below 80%**: The first mutation sweep flagged `click-mutually-exclusive-options` at 76.0% (19/25) and `click-key-value-param-type` at 56.0% (14/25) due to untested `default_map` symmetry directions, missing `Argument` coexistence checks, and dead defensive branches. Hardening the test suites and removing redundant guards lifted kill rates to 96.0% on both tasks.
4. **G6 signature false positives**: `check_instruction_leak` initially flagged multi-line parameter type annotations (such as `exclusive_with: cabc.Sequence[str] = (),`) as leaked solution body lines; adding an explicit parameter-annotation filter resolved the false positive while keeping implementation body checks intact.

## Manual interventions

None of the shipped files under `tasks/` were hand-edited after generation; every change was applied cleanly to the factory pipeline (`factory/*.py`) or the cached generation seed and rebuilt deterministically via `make replay`.
