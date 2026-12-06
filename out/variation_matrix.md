# Variation matrix and cross-task isolation

## Structural variation across tasks

| Task ID | Category | Primary file | Public symbols | Error types | Lines (+ / -) |
|---|---|---|---|---|---|
| `click-command-aliases` | `command-dispatch` | `src/click/core.py` | `Command.aliases`, `Group.add_command` | `TypeError`, `ValueError` | +94 / -6 |
| `click-duration-param-type` | `param-type` | `src/click/types.py` | `Duration`, `DurationInfoDict`, `click.Duration` | `BadParameter`, `TypeError`, `ValueError` | +131 / -0 |
| `click-key-value-param-type` | `value-aggregation` | `src/click/core.py` | `KeyValue`, `KeyValueInfoDict`, `click.KeyValue` | `BadParameter`, `ValueError` | +121 / -2 |
| `click-mutually-exclusive-options` | `parameter-constraints` | `src/click/core.py` | `Option.exclusive_with` | `TypeError`, `UsageError`, `ValueError` | +94 / -0 |
| `click-option-help-sections` | `help-rendering` | `src/click/core.py` | `HelpFormatter.write_option_sections`, `Option.help_section` | `ValueError` | +24 / -5 |

## Cross-task feature test grid (solution row vs test suite column)

| Solution \ Tests | `click-command-aliases` | `click-duration-param-type` | `click-key-value-param-type` | `click-mutually-exclusive-options` | `click-option-help-sections` |
|---|---|---|---|---|---|
| `click-command-aliases` | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| `click-duration-param-type` | 0.00 | 1.00 | 0.00 | 0.00 | 0.00 |
| `click-key-value-param-type` | 0.00 | 0.00 | 1.00 | 0.00 | 0.00 |
| `click-mutually-exclusive-options` | 0.00 | 0.00 | 0.00 | 1.00 | 0.00 |
| `click-option-help-sections` | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 |
