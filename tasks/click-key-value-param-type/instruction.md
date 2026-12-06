# Add `click.KeyValue` parameter type to click

## Background
CLI flags like `--label env=prod --label team=core` or `--header X-A:1` are commonly repeated with `multiple=True`. Click currently returns a tuple of raw strings, leaving each command to split pairs, handle values that contain the separator, and enforce duplicate-key rules manually. Adding `click.KeyValue` provides clean key-value parsing and native dictionary aggregation with `multiple=True`.

## What to build
Export `KeyValue` from `click` (`click.KeyValue`) and `click.types` (`click.types.KeyValue`):

```python
class KeyValue(ParamType[dict[str, str]]):
    name = "key_value"

    def __init__(
        self,
        separator: str = "=",
        on_duplicate: t.Literal["error", "last", "first"] = "error",
    ) -> None: ...
```

## Behaviour
1. Constructor validation:
   - `separator` must be a non-empty `str`; otherwise raise `ValueError`.
   - `on_duplicate` must be one of `"error"`, `"last"`, or `"first"`; otherwise raise `ValueError`.
2. Single-value conversion (`convert(value, param, ctx)`):
   - Splits `value` on the **first** occurrence of `separator` only, so the value portion may contain additional occurrences of `separator` (e.g. `"url=https://a.example?x=1"` parses as `{"url": "https://a.example?x=1"}`).
   - Empty values after the separator (e.g. `"flag="`) are valid and parse as `{"flag": ""}`.
   - If `separator` is absent from `value`, call `self.fail(...)` raising `BadParameter` (`"{value!r} must contain separator {separator!r}."`).
   - If the key before the separator is empty (e.g. `"=val"`), call `self.fail(...)` raising `BadParameter` (`"Key cannot be empty in {value!r}."`).
   - If `value` is already a `Mapping`, validate no empty keys and return a `dict[str, str]` copy.
3. `multiple=True` aggregation (in `Parameter.type_cast_value`):
   - When no value is provided (`value is None`) and `multiple=True`, return `{}` instead of `()`.
   - When multiple pairs are provided (via repeated CLI flags, `envvar` splitting, or `default`), merge them into a single `dict[str, str]` honoring `on_duplicate`:
     - `"error"`: raise `BadParameter` naming the duplicate key (`"Duplicate key {key!r}."`).
     - `"last"`: overwrite earlier entries with later values.
     - `"first"`: keep the first entry and ignore later duplicates.
   - A `Mapping` passed as `default` with `multiple=True` passes through as a validated `dict`.
4. `get_metavar(param, ctx)` returns `f"KEY{self.separator}VALUE"` (for example `KEY=VALUE` or `KEY:VALUE`).
5. `to_info_dict()` returns `"param_type": "KeyValue"`, `"name": "key_value"`, `"separator"`, and `"on_duplicate"`.

## Examples
```console
$ cli -m env=prod -m region=us-east
{'env': 'prod', 'region': 'us-east'}

$ cli -m env=prod -m env=dev
Error: Invalid value for '-m': Duplicate key 'env'.

$ cli --help
Usage: cli [OPTIONS]

Options:
  -m KEY=VALUE  Metadata pairs.
  --help        Show this message and exit.
```

## Out of scope
- Typed value coercion inside pairs (values are always `str`).
- Escaping the separator inside keys.

## Notes
Work in the existing code style. All existing tests must keep passing.
