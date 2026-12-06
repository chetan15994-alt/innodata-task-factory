import pytest

import click
from click.testing import CliRunner


def test_key_value_single_and_extra_separators():
    runner = CliRunner()

    @click.command()
    @click.option("-p", "--pair", type=click.KeyValue())
    def cli(pair):
        click.echo(repr(pair))

    r1 = runner.invoke(cli, ["-p", "url=https://a.example?x=1&y=2"])
    assert r1.exit_code == 0
    assert r1.output.strip() == "{'url': 'https://a.example?x=1&y=2'}"

    r2 = runner.invoke(cli, ["-p", "empty="])
    assert r2.exit_code == 0
    assert r2.output.strip() == "{'empty': ''}"

    r3 = runner.invoke(cli, [])
    assert r3.exit_code == 0
    assert r3.output.strip() == "None"


def test_key_value_errors_missing_sep_and_empty_key():
    runner = CliRunner()

    @click.command()
    @click.option("-p", "--pair", type=click.KeyValue())
    def cli(pair):
        click.echo(pair)

    r_no_sep = runner.invoke(cli, ["-p", "noval"])
    assert r_no_sep.exit_code == 2
    assert "must contain separator" in r_no_sep.output

    r_empty_key = runner.invoke(cli, ["-p", "=value"])
    assert r_empty_key.exit_code == 2
    assert "Key cannot be empty" in r_empty_key.output


def test_key_value_custom_separator_and_metavar():
    runner = CliRunner()

    @click.command()
    @click.option("-h", "--header", type=click.KeyValue(separator=":"), multiple=True)
    def cli(header):
        click.echo(repr(header))

    h_res = runner.invoke(cli, ["--help"])
    assert h_res.exit_code == 0
    assert "KEY:VALUE" in h_res.output

    res = runner.invoke(cli, ["-h", "Accept:application/json", "-h", "Host:a:8080"])
    assert res.exit_code == 0
    assert res.output.strip() == "{'Accept': 'application/json', 'Host': 'a:8080'}"


def test_key_value_multiple_empty_returns_dict():
    runner = CliRunner()

    @click.command()
    @click.option("-m", type=click.KeyValue(), multiple=True)
    def cli(m):
        click.echo(f"{type(m).__name__}:{m}")

    res = runner.invoke(cli, [])
    assert res.exit_code == 0
    assert res.output.strip() == "dict:{}"


def test_key_value_multiple_required_missing_raises():
    runner = CliRunner()

    @click.command()
    @click.option("-m", type=click.KeyValue(), multiple=True, required=True)
    def cli(m):
        click.echo(repr(m))

    res = runner.invoke(cli, [])
    assert res.exit_code == 2
    assert "Missing option '-m'" in res.output


@pytest.mark.parametrize(
    ("policy", "expected_code", "expected_out"),
    [
        ("error", 2, "Duplicate key 'env'"),
        ("last", 0, "{'env': 'prod', 'region': 'us'}"),
        ("first", 0, "{'env': 'dev', 'region': 'us'}"),
    ],
)
def test_key_value_duplicate_policies(policy, expected_code, expected_out):
    runner = CliRunner()

    @click.command()
    @click.option("-m", type=click.KeyValue(on_duplicate=policy), multiple=True)
    def cli(m):
        click.echo(repr(m))

    res = runner.invoke(cli, ["-m", "env=dev", "-m", "region=us", "-m", "env=prod"])
    assert res.exit_code == expected_code
    assert expected_out in res.output


def test_key_value_envvar_splitting_with_multiple():
    runner = CliRunner()

    @click.command()
    @click.option(
        "-m", type=click.KeyValue(on_duplicate="last"), multiple=True, envvar="APP_META"
    )
    def cli(m):
        click.echo(repr(m))

    res = runner.invoke(cli, [], env={"APP_META": "a=1 b=2 a=3"})
    assert res.exit_code == 0
    assert res.output.strip() == "{'a': '3', 'b': '2'}"


def test_key_value_default_mapping_passthrough():
    runner = CliRunner()

    @click.command()
    @click.option(
        "-m",
        type=click.KeyValue(),
        multiple=True,
        default={"env": "staging"},
    )
    def cli(m):
        click.echo(repr(m))

    res = runner.invoke(cli, [])
    assert res.exit_code == 0
    assert res.output.strip() == "{'env': 'staging'}"


def test_key_value_constructor_and_info_dict():
    with pytest.raises(ValueError, match="separator"):
        click.KeyValue(separator="")
    with pytest.raises(ValueError, match="on_duplicate"):
        click.KeyValue(on_duplicate="ignore")  # type: ignore[arg-type]

    kv = click.KeyValue(separator=":", on_duplicate="first")
    assert repr(kv) == "KeyValue(separator=':', on_duplicate='first')"
    assert kv.to_info_dict() == {
        "param_type": "KeyValue",
        "name": "key_value",
        "separator": ":",
        "on_duplicate": "first",
    }
    with pytest.raises(click.BadParameter, match="not a valid key-value pair"):
        kv.convert(123, None, None)
    with pytest.raises(click.BadParameter, match="empty"):
        kv.convert({"": "val"}, None, None)


def test_key_value_default_none_and_non_kv_coexistence():
    runner = CliRunner()

    @click.command()
    @click.option("-m", type=click.KeyValue(), multiple=True, default=None)
    @click.option("-t", "--tag", multiple=True)
    @click.argument("items", nargs=-1)
    def cli(m, tag, items):
        click.echo(f"{type(m).__name__}:{m}:{tag}:{items}")

    r_empty = runner.invoke(cli, [])
    assert r_empty.exit_code == 0
    assert r_empty.output.strip() == "dict:{}:():()"

    r_single_req = click.Option(["-p"], type=click.KeyValue(), required=True)
    assert r_single_req.value_is_missing(()) is False

    r_mixed = runner.invoke(cli, ["-t", "a", "-m", "k=v", "x", "y"])
    assert r_mixed.exit_code == 0
    assert r_mixed.output.strip() == "dict:{'k': 'v'}:('a',):('x', 'y')"
