from datetime import timedelta

import pytest

import click
from click.testing import CliRunner


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("45", timedelta(seconds=45)),
        ("2.5", timedelta(seconds=2.5)),
        ("90s", timedelta(seconds=90)),
        ("15m", timedelta(minutes=15)),
        ("2h", timedelta(hours=2)),
        ("3d", timedelta(days=3)),
        ("1h30m", timedelta(hours=1, minutes=30)),
        ("1d2h30m15s", timedelta(days=1, hours=2, minutes=30, seconds=15)),
        ("1m30.5s", timedelta(minutes=1, seconds=30.5)),
    ],
)
def test_duration_valid_strings(raw, expected):
    runner = CliRunner()

    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        click.echo(repr(timeout))

    result = runner.invoke(cli, ["--timeout", raw])
    assert result.exit_code == 0
    assert result.output.strip() == repr(expected)


@pytest.mark.parametrize(
    "bad",
    ["", "   ", "-5", "-5s", "10w", "abc", "30m1h", "1h2h", "1h 30m", "1H30M", " 10s", "10s "],
)
def test_duration_rejects_invalid_strings(bad):
    runner = CliRunner()

    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        click.echo(timeout)

    result = runner.invoke(cli, ["--timeout", bad])
    assert result.exit_code == 2
    assert "is not a valid duration" in result.output


def test_duration_bounds_inclusive_and_rejected():
    dt = click.Duration(min=timedelta(seconds=10), max=timedelta(minutes=2))
    assert dt.convert("10s", None, None) == timedelta(seconds=10)
    assert dt.convert("2m", None, None) == timedelta(minutes=2)

    with pytest.raises(click.BadParameter, match="must be at least"):
        dt.convert("9s", None, None)

    with pytest.raises(click.BadParameter, match="must be at most"):
        dt.convert("121s", None, None)


def test_duration_constructor_validation():
    with pytest.raises(TypeError):
        click.Duration(min=10)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        click.Duration(max="10s")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        click.Duration(min=timedelta(seconds=-1))
    with pytest.raises(ValueError):
        click.Duration(max=timedelta(seconds=-1))
    with pytest.raises(ValueError):
        click.Duration(min=timedelta(seconds=20), max=timedelta(seconds=10))


def test_duration_timedelta_passthrough_and_negative_rejection():
    dt = click.Duration(min=timedelta(seconds=5))
    assert dt.convert(timedelta(seconds=5), None, None) == timedelta(seconds=5)
    with pytest.raises(click.BadParameter, match="negative"):
        dt.convert(timedelta(seconds=-5), None, None)
    with pytest.raises(click.BadParameter, match="is not a valid duration"):
        dt.convert(123, None, None)


def test_duration_default_passthrough_and_help_metavar():
    runner = CliRunner()

    @click.command()
    @click.option(
        "--timeout",
        type=click.Duration(),
        default=timedelta(minutes=5),
        show_default=True,
        help="Request timeout.",
    )
    def cli(timeout):
        click.echo(int(timeout.total_seconds()))

    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "--timeout DURATION" in help_res.output
    assert "default: 0:05:00" in help_res.output

    def_res = runner.invoke(cli, [])
    assert def_res.exit_code == 0
    assert def_res.output.strip() == "300"


def test_duration_envvar_and_multiple():
    runner = CliRunner()

    @click.command()
    @click.option("--retry", type=click.Duration(), multiple=True, envvar="RETRY_DELAYS")
    def cli(retry):
        click.echo(",".join(str(int(d.total_seconds())) for d in retry))

    res_cli = runner.invoke(cli, ["--retry", "5s", "--retry", "1m"])
    assert res_cli.exit_code == 0
    assert res_cli.output.strip() == "5,60"

    res_env = runner.invoke(cli, [], env={"RETRY_DELAYS": "10s 2m"})
    assert res_env.exit_code == 0
    assert res_env.output.strip() == "10,120"


def test_duration_to_info_dict():
    dt = click.Duration(min=timedelta(seconds=1), max=timedelta(minutes=1))
    assert "Duration(" in repr(dt)
    assert dt.to_info_dict() == {
        "param_type": "Duration",
        "name": "duration",
        "min": 1.0,
        "max": 60.0,
    }
