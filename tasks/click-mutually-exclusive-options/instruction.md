# Add `exclusive_with` mutually exclusive constraint to `click.Option`

## Background
CLI commands often offer competing options such as `--json` and `--yaml` or `--quiet` and `--verbose` that cannot be combined meaningfully. Without declarative support on `Option`, authors must duplicate `ParameterSource` checks across command callbacks and manually keep `--help` notes synchronized. Adding `exclusive_with` to `click.Option` enforces mutual exclusion automatically during parsing and documents it in `--help`.

## What to build
Add an `exclusive_with` parameter to `click.Option`:

```python
class Option(Parameter):
    def __init__(
        self,
        ...,
        exclusive_with: cabc.Sequence[str] = (),
        **attrs: t.Any,
    ) -> None: ...
```

## Behaviour
1. `exclusive_with` defaults to `()` and accepts a sequence of Python parameter names (e.g. `exclusive_with=("yaml",)` or `exclusive_with=["quiet"]`).
   - Passing a bare `str` raises `TypeError`.
   - Including the option's own parameter `name` in `exclusive_with` raises `ValueError`.
   - Referencing an unknown option name that is not present on the `Command` raises `ValueError` when the `Command` is initialized or parsed.
2. Mutual exclusion is **symmetric**: if option `a` declares `exclusive_with=("b",)`, then passing both `a` and `b` fails even if `b` did not declare `exclusive_with=("a",)`.
3. An option counts as supplied only when its `ParameterSource` is `COMMANDLINE`, `ENVIRONMENT`, or `PROMPT` (specifically `source is not None and source < ParameterSource.DEFAULT_MAP`). Options populated solely by `default` or `Context.default_map` do not trigger conflicts.
4. When two mutually exclusive options are both supplied, parsing raises `click.UsageError` naming both options by their primary CLI option string (the first entry in each option's `opts`, e.g. `"--json"` and `"--yaml"`):
   `"Illegal usage: {opt_a} is mutually exclusive with {opt_b}."`
5. In `--help`, each option involved in an exclusion pair (including the symmetric peer) displays `[mutually exclusive with: <flags>]` inside the option's bracketed metadata alongside `env var`, `default`, or `required`.

## Examples
```console
$ cli --json --yaml
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Illegal usage: --json is mutually exclusive with --yaml.

$ cli --help
Usage: cli [OPTIONS]

Options:
  --json  Emit JSON.  [mutually exclusive with: --yaml]
  --yaml  Emit YAML.  [mutually exclusive with: --json]
  --help  Show this message and exit.
```

## Out of scope
- Required-group ("at least one of") constraints or positional `Argument` exclusivity.
- Per-flag secondary option differentiation beyond the primary option flag name.

## Notes
Work in the existing code style. All existing tests must keep passing.
