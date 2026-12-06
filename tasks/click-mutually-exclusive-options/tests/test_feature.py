import pytest

import click
from click.testing import CliRunner


def test_exclusive_allows_either_or_neither():
    runner = CliRunner()

    @click.command()
    @click.option("--json", "as_json", is_flag=True, exclusive_with=("as_yaml",))
    @click.option("--yaml", "as_yaml", is_flag=True)
    def cli(as_json, as_yaml):
        click.echo(f"json={as_json} yaml={as_yaml}")

    r0 = runner.invoke(cli, [])
    assert r0.exit_code == 0
    assert r0.output.strip() == "json=False yaml=False"

    r1 = runner.invoke(cli, ["--json"])
    assert r1.exit_code == 0
    assert r1.output.strip() == "json=True yaml=False"

    r2 = runner.invoke(cli, ["--yaml"])
    assert r2.exit_code == 0
    assert r2.output.strip() == "json=False yaml=True"


def test_exclusive_conflict_symmetric_and_reverse_order():
    runner = CliRunner()

    @click.command()
    @click.option("--json", "as_json", is_flag=True, exclusive_with=("as_yaml",))
    @click.option("--yaml", "as_yaml", is_flag=True)
    def cli(as_json, as_yaml):
        click.echo("ok")

    r_fwd = runner.invoke(cli, ["--json", "--yaml"])
    assert r_fwd.exit_code == 2
    assert "--json" in r_fwd.output
    assert "--yaml" in r_fwd.output
    assert "mutually exclusive" in r_fwd.output

    r_rev = runner.invoke(cli, ["--yaml", "--json"])
    assert r_rev.exit_code == 2
    assert "--json" in r_rev.output
    assert "--yaml" in r_rev.output


def test_exclusive_envvar_triggers_conflict():
    runner = CliRunner()

    @click.command()
    @click.option("--token", envvar="APP_TOKEN", exclusive_with=("key_file",))
    @click.option("--key-file", envvar="APP_KEY_FILE")
    def cli(token, key_file):
        click.echo(f"{token}:{key_file}")

    r_cli_env = runner.invoke(cli, ["--token", "abc"], env={"APP_KEY_FILE": "/tmp/k"})
    assert r_cli_env.exit_code == 2
    assert "--token" in r_cli_env.output
    assert "--key-file" in r_cli_env.output

    r_env_env = runner.invoke(
        cli, [], env={"APP_TOKEN": "abc", "APP_KEY_FILE": "/tmp/k"}
    )
    assert r_env_env.exit_code == 2
    assert "mutually exclusive" in r_env_env.output

    r_env_only = runner.invoke(cli, [], env={"APP_KEY_FILE": "/tmp/k"})
    assert r_env_only.exit_code == 0
    assert r_env_only.output.strip() == "None:/tmp/k"


def test_exclusive_defaults_and_default_map_do_not_conflict():
    runner = CliRunner()

    @click.command()
    @click.option("--fast", is_flag=True, default=True, exclusive_with=("thorough",))
    @click.option("--thorough", is_flag=True, default=False)
    @click.option("--mode-a", default="a", exclusive_with=("mode_b",))
    @click.option("--mode-b", default="b")
    def cli(fast, thorough, mode_a, mode_b):
        click.echo(f"{fast}:{thorough}:{mode_a}:{mode_b}")

    res = runner.invoke(cli, [])
    assert res.exit_code == 0
    assert res.output.strip() == "True:False:a:b"

    res_map = runner.invoke(cli, [], default_map={"mode_a": "x", "mode_b": "y"})
    assert res_map.exit_code == 0
    assert res_map.output.strip() == "True:False:x:y"

    res_override_b = runner.invoke(cli, ["--mode-b", "y"], default_map={"mode_a": "x"})
    assert res_override_b.exit_code == 0

    res_override = runner.invoke(cli, ["--mode-a", "x"], default_map={"mode_b": "y"})
    assert res_override.exit_code == 0


def test_exclusive_help_renders_symmetric_notes():
    runner = CliRunner()

    @click.command()
    @click.argument("target", required=False)
    @click.option("--dry-run", is_flag=True, help="Dry run.")
    @click.option("--json", "as_json", is_flag=True, help="JSON output.", exclusive_with=("as_yaml",))
    @click.option("--yaml", "as_yaml", is_flag=True, help="YAML output.")
    def cli(target, dry_run, as_json, as_yaml):
        click.echo(f"{target}:{dry_run}:{as_json}:{as_yaml}")

    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "mutually exclusive with: --yaml" in res.output
    assert "mutually exclusive with: --json" in res.output
    assert "--dry-run" in res.output

    run_ok = runner.invoke(cli, ["item", "--dry-run", "--json"])
    assert run_ok.exit_code == 0
    assert run_ok.output.strip() == "item:True:True:False"


def test_exclusive_configuration_errors():
    with pytest.raises(TypeError):
        click.Option(["--a"], exclusive_with="b")  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        click.Option(["--a"], exclusive_with=("a",))

    with pytest.raises(ValueError, match="Unknown option name"):
        @click.command()
        @click.option("--a", exclusive_with=("missing",))
        def bad_cli(a):
            pass


def test_exclusive_three_way_and_short_flag_names():
    runner = CliRunner()

    @click.command()
    @click.option("-q", "--quiet", is_flag=True, exclusive_with=("verbose", "debug"))
    @click.option("-v", "--verbose", is_flag=True)
    @click.option("--debug", is_flag=True)
    def cli(quiet, verbose, debug):
        click.echo("ok")

    r1 = runner.invoke(cli, ["-q", "--debug"])
    assert r1.exit_code == 2
    assert "-q" in r1.output and "--debug" in r1.output

    r2 = runner.invoke(cli, ["-v", "--debug"])
    assert r2.exit_code == 0
