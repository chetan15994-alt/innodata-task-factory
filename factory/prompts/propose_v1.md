# Propose Click feature candidates (v1)

You are a senior maintainer of `pallets/click`. Given an AST summary of click's public API, modules, `ParamType` subclasses, core constructor signatures, test map, and documentation index, propose **12 distinct new feature candidates**.

## Strict rules
1. Every candidate must be a **new feature or behaviour extension** — no bug fixes, no internal refactors, no docs-only changes.
2. No proposed symbol, class, or keyword parameter may already exist in `pallets/click` at `base_commit` or `main`.
3. Every feature must fit click's existing architecture and idioms (`ParamType`, `Option`, `Command`, `Group`, `HelpFormatter`, `Context`, `CliRunner`).
4. Every feature must be testable locally with `pytest` and `click.testing.CliRunner` with **zero network access**.
5. Scope: implementable cleanly in roughly **40–250 changed lines** across 1–3 files.
6. Spread the 12 candidates across all 7 categories:
   - `param-type`
   - `parameter-constraints`
   - `help-rendering`
   - `command-dispatch`
   - `value-aggregation`
   - `context/runtime`
   - `testing-utilities`
7. Include a thoughtful mix of realistic, high-value capabilities (including strong candidates along the quality bar below) plus varied alternatives so the downstream selector can enforce upstream checks and diversity.

## Quality bar examples
- `click-duration-param-type` (`param-type`): `click.Duration(min=None, max=None)` parsing `"90s"`, `"15m"`, `"1h30m"`, `"2d"`, or plain seconds `"45"` into `datetime.timedelta`.
- `click-mutually-exclusive-options` (`parameter-constraints`): `exclusive_with=("other",)` option argument raising `UsageError` when two mutually exclusive options are supplied.
- `click-option-help-sections` (`help-rendering`): `help_section="Network"` option argument grouping options under titled help sections in declaration order.
- `click-command-aliases` (`command-dispatch`): `aliases=["rm", "del"]` on `@group.command` resolving aliases, preserving `ctx.info_name`, rendering `remove (rm, del)` in help, and keeping shell completion primary-only.
- `click-key-value-param-type` (`value-aggregation`): `click.KeyValue(separator="=", on_duplicate="error"|"last"|"first")` aggregating `multiple=True` options into a `dict`.

## Output format
Return ONLY a valid JSON array of 12 objects with keys:
- `id`: kebab-case identifier starting with `click-`
- `title`: short descriptive title
- `category`: one of the 7 categories above
- `user_story`: 1–2 sentences describing who needs this and why
- `public_api_change`: exact Python signature or class/parameter addition
- `api_symbols`: list of new Python symbol or parameter names introduced (used for automated upstream collision checking)
- `behaviour_rules`: list of 4–7 concrete rules
- `edge_cases`: list of 3–5 edge cases
- `files_likely_touched`: list of relative paths under `src/click/` (1–3 files)
- `why_not_upstream`: short explanation of what exists today and why this is genuinely new
