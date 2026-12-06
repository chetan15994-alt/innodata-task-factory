# Add `help_section` grouping to `click.Option`

## Background
CLI tools with many options become hard to scan when `--help` puts every flag under a single `"Options:"` heading. Grouping related options under custom section headings such as `"Network:"` or `"Output:"` improves readability without requiring users to subclass `Command.format_options`. Adding `help_section` to `click.Option` makes option section grouping declarative.

## What to build
Add `help_section` to `click.Option` and a section rendering helper on `click.HelpFormatter`:

```python
class Option(Parameter):
    def __init__(
        self,
        ...,
        help_section: str | None = None,
        **attrs: t.Any,
    ) -> None: ...

class HelpFormatter:
    def write_option_sections(
        self,
        sections: cabc.Mapping[str, cabc.Iterable[tuple[str, str]]],
    ) -> None: ...
```

## Behaviour
1. `help_section` defaults to `None`. If a non-`None` value is passed, it must be a non-empty, non-whitespace string; otherwise `Option.__init__` raises `ValueError`.
2. In `Command.format_options(ctx, formatter)`:
   - Each visible `Option` (where `get_help_record(ctx)` is not `None`) is placed into the section named `option.help_section`, or `"Options"` when `option.help_section` is `None`.
   - Sections appear in the exact order of **first appearance** of a visible option belonging to that section.
   - Within each section, options preserve their declaration order.
3. Hidden options (`hidden=True`) are skipped before creating sections. If every option assigned to a section is hidden, that section heading is not emitted.
4. Works identically on both `click.Command` and `click.Group` (for `Group`, option sections appear before the `"Commands:"` section).
5. When no options specify `help_section`, the output is identical to standard Click (`"Options:"`).

## Examples
```console
$ cli --help
Usage: cli [OPTIONS]

Network:
  --host TEXT  Server hostname.
  --port INT   Server port.

Options:
  --verbose  Enable verbose logging.
  --help     Show this message and exit.
```

## Out of scope
- Sorting options alphabetically inside sections or configuring section descriptions.
- Custom section grouping for positional `Argument` parameters.

## Notes
Work in the existing code style. All existing tests must keep passing.
