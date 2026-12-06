# Write task instruction specification (v1)

Write a complete, unambiguous `instruction.md` specification as a `pallets/click` maintainer would write a feature design issue.

## Rules
1. State every detail an engineer needs to implement the feature **without seeing the tests**:
   - Exact public API signatures, class/method/parameter names, types, and default values.
   - Numbered behaviour rules covering every normal case, edge case, error condition, and interaction with existing click features (`default`, `envvar`, `multiple`, `--help`, `CliRunner`, etc.).
   - Exact error exception classes (e.g. `click.BadParameter`, `click.UsageError`, `ValueError`, `TypeError`) and exact error message templates/substrings where applicable.
   - Exact `--help` formatting where help output changes.
2. Follow this exact structure:
   - `# Add <feature> to click`
   - `## Background` (2–3 concise sentences)
   - `## What to build` (exact API signatures and exports)
   - `## Behaviour` (numbered list)
   - `## Examples` (console fence with real CLI invocations and exact expected output)
   - `## Out of scope` (bullet list)
   - `## Notes` (`Work in the existing code style. All existing tests must keep passing.`)
3. Never mention test file names, test function names, or private internal implementation details.
4. Keep prose crisp, plain, and technical. Avoid buzzwords.
