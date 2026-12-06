# Add `click.Duration` parameter type to click

## Background
CLI tools frequently accept timeouts, retention windows, and retry intervals as command-line options or environment variables. Today users either pass raw integer seconds or write custom `ParamType` subclasses to parse human-readable strings like `"1h30m"` into `datetime.timedelta` values. Adding a built-in `click.Duration` type standardizes duration parsing, range validation, and `--help` metadata across Click applications.

## What to build
Export `Duration` from `click` (`click.Duration`) and `click.types` (`click.types.Duration`):

```python
class Duration(ParamType[datetime.timedelta]):
    name = "duration"

    def __init__(
        self,
        min: datetime.timedelta | None = None,
        max: datetime.timedelta | None = None,
    ) -> None: ...
```

## Behaviour
1. `Duration(min=None, max=None)` validates constructor bounds immediately:
   - If `min` or `max` is not `None` and not a `datetime.timedelta`, raise `TypeError`.
   - If `min < timedelta(0)` or `max < timedelta(0)`, raise `ValueError`.
   - If both `min` and `max` are given and `min > max`, raise `ValueError`.
2. `convert(value, param, ctx)` returns a `datetime.timedelta`:
   - If `value` is already a `datetime.timedelta`: reject negative values (`< timedelta(0)`) via `self.fail(...)`, enforce `min`/`max` bounds, and return `value`.
   - If `value` is not a `str` (and not `timedelta`), fail with `BadParameter`.
   - Empty or whitespace-only strings fail with `BadParameter`.
   - Plain non-negative integer or decimal strings (such as `"45"` or `"2.5"`) parse as seconds (`timedelta(seconds=float(value))`).
   - Suffixed strings use lowercase units in descending magnitude order: `d` (days), `h` (hours), `m` (minutes), `s` (seconds), where each unit appears at most once with a non-negative integer or decimal number and no internal spaces (for example `"90s"`, `"15m"`, `"1h30m"`, `"1d2h30m15s"`, `"1m30.5s"`).
   - Negative signs, unknown units (e.g. `"5w"`), out-of-order units (e.g. `"30m1h"`), duplicate units (e.g. `"1h2h"`), and uppercase units fail with `BadParameter` (`"{value!r} is not a valid duration."`).
3. Bounds enforcement is inclusive: values strictly less than `min` or strictly greater than `max` fail with `BadParameter` including `"must be at least"` or `"must be at most"`.
4. `to_info_dict()` includes `"param_type": "Duration"`, `"name": "duration"`, `"min"` (`min.total_seconds()` or `None`), and `"max"` (`max.total_seconds()` or `None`).
5. In `--help`, an option using `click.Duration()` displays the `DURATION` metavar, and `show_default=True` renders `timedelta` defaults cleanly.
6. Works cleanly with `default`, `envvar`, and `multiple=True`.

## Examples
```console
$ cli --timeout 1h30m
Timeout: 1:30:00

$ cli --timeout 45
Timeout: 0:00:45

$ cli --timeout -5s
Error: Invalid value for '--timeout': '-5s' is not a valid duration.

$ cli --help
Usage: cli [OPTIONS]

Options:
  --timeout DURATION  Request timeout.
  --help              Show this message and exit.
```

## Out of scope
- Month/year calendar units (`M`, `y`) or sub-second unit suffixes (`ms`, `us`).
- Automatic type inference from a bare `default=timedelta(...)` without `type=click.Duration()`.

## Notes
Work in the existing code style. All existing tests must keep passing.
