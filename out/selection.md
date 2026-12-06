# Feature selection summary

Proposed: 12 | Passed upstream/collision checks: 9 | Rejected at upstream check: 3 | Selected: 5

## Selected tasks (5)

| # | Task ID | Category | Primary files | Public API |
|---|---|---|---|---|
| 1 | `click-duration-param-type` | `param-type` | `src/click/types.py` | `click.Duration(min: timedelta | None = None, max: timedelta | None = None) -> ParamType[timedelta]` |
| 2 | `click-mutually-exclusive-options` | `parameter-constraints` | `src/click/core.py` | `click.Option(..., exclusive_with: cabc.Sequence[str] = ())` |
| 3 | `click-option-help-sections` | `help-rendering` | `src/click/core.py, src/click/formatting.py` | `click.Option(..., help_section: str | None = None)` |
| 4 | `click-command-aliases` | `command-dispatch` | `src/click/core.py, src/click/shell_completion.py` | `Group.add_command(cmd, name=None, *, aliases: cabc.Sequence[str] | None = None) and @group.command(..., aliases=...)` |
| 5 | `click-key-value-param-type` | `value-aggregation` | `src/click/core.py, src/click/types.py` | `click.KeyValue(separator: str = '=', on_duplicate: Literal['error', 'last', 'first'] = 'error') -> ParamType[dict[str, str]]` |

## Rejected at upstream / collision check

| Task ID | Category | Reason |
|---|---|---|
| `click-custom-version-option` | `context/runtime` | Symbol click.custom_version_option already exported at base_commit; Upstream symbol collision at HEAD: HEAD:src/click/decorators.py:559:def custom_version_option( |
| `click-parameter-spec` | `context/runtime` | Upstream symbol collision at origin/main: origin/main:src/click/core.py:2558:    def spec(self) -> str: |
| `click-choice-aliases` | `value-aggregation` | Symbol click.Choice already exported at base_commit; Upstream symbol collision at HEAD: HEAD:src/click/types.py:342:class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]): |

## Surviving backups not selected in top 5

| Task ID | Category | Reason not selected |
|---|---|---|
| `click-byte-size-param-type` | `param-type` | Duplicate category 'param-type' |
| `click-requires-option` | `parameter-constraints` | Duplicate category 'parameter-constraints' |
| `click-context-timing` | `context/runtime` | Lower diversity score / backup candidate after top 5 filled |
| `click-runner-env-prefix` | `testing-utilities` | Lower diversity score / backup candidate after top 5 filled |
