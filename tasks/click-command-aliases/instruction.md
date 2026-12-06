# Add command aliases to `click.Group`

## Background
CLI suites such as `git` or package managers frequently provide short aliases like `rm` and `del` for `remove` or `co` for `checkout`. Currently `click.Group` stores a flat mapping from one canonical name to each `Command`, requiring manual subclassing of `get_command` and `format_commands` to support aliases cleanly. Built-in alias support on `Group` and `Command` provides validation, dispatch, help rendering, and shell completion integration out of the box.

## What to build
Support `aliases` on `Command`, `Group.add_command`, and `@group.command(...)` / `@group.group(...)`:

```python
class Command:
    def __init__(
        self,
        ...,
        aliases: cabc.Sequence[str] | None = None,
    ) -> None: ...

class Group(Command):
    def add_command(
        self,
        cmd: Command,
        name: str | None = None,
        *,
        aliases: cabc.Sequence[str] | None = None,
    ) -> None: ...
```

## Behaviour
1. `aliases` accepts a sequence of non-empty strings (or `None` / empty sequence).
   - Passing a bare `str` for `aliases` raises `TypeError`.
   - Empty or whitespace-only alias strings, duplicate entries inside `aliases`, or an alias equal to the command's primary `name` raise `ValueError`.
2. In `Group.add_command(cmd, name=None, *, aliases=None)`:
   - If `aliases` is `None`, use `cmd.aliases`.
   - If the command's primary `name` collides with an already-registered alias on the group, raise `ValueError`.
   - If any alias collides with an already-registered command name or another registered alias on the group, raise `ValueError`.
3. Dispatch and context:
   - `Group.get_command(ctx, cmd_name)` resolves both primary command names and registered aliases (including through `ctx.token_normalize_func` and nested groups).
   - When invoked via an alias, `ctx.info_name` on the subcommand's `Context` equals the alias string typed by the user.
4. Help formatting:
   - `Group.format_commands(ctx, formatter)` lists aliased commands as `"{name} ({alias1}, {alias2})"` in the `Commands:` table, adjusting column width limits accordingly.
   - Commands without aliases render identically to standard Click (`"{name}"`).
   - Hidden commands (`hidden=True`) stay hidden from `--help` even if they define aliases.
5. Shell completion:
   - `Group.list_commands(ctx)` and `Group.shell_complete(ctx, incomplete)` yield only primary command names, never duplicate alias entries, while typing an alias before completing options still resolves the target command.

## Examples
```console
$ cli rm file.txt
info_name=rm removing file.txt

$ cli --help
Usage: cli [OPTIONS] COMMAND [ARGS]...

Commands:
  info              Show details.
  remove (rm, del)  Remove a resource.
```

## Out of scope
- Option-flag aliases or deprecated alias warnings.

## Notes
Work in the existing code style. All existing tests must keep passing.
