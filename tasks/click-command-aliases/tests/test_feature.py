import pytest

import click
from click.shell_completion import ShellComplete
from click.testing import CliRunner


def test_command_aliases_invocation_and_info_name():
    runner = CliRunner()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"], help="Remove a resource.")
    @click.argument("target")
    @click.pass_context
    def remove(ctx, target):
        click.echo(f"{ctx.info_name}:{target}")

    for cmd_token in ("remove", "rm", "del"):
        res = runner.invoke(cli, [cmd_token, "item.txt"])
        assert res.exit_code == 0
        assert res.output.strip() == f"{cmd_token}:item.txt"


def test_add_command_with_aliases_and_help_rendering():
    runner = CliRunner()

    @click.group()
    def cli():
        pass

    @click.command(help="Show details.")
    def info():
        click.echo("info")

    @click.command(help="Remove a resource.")
    def remove():
        click.echo("removed")

    cli.add_command(info)
    cli.add_command(remove, aliases=["rm", "del"])

    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "remove (rm, del)" in res.output
    assert "info  " in res.output
    assert "info (" not in res.output


def test_nested_group_aliases():
    runner = CliRunner()

    @click.group()
    def cli():
        pass

    @cli.group(aliases=["cfg"])
    @click.pass_context
    def config(ctx):
        click.echo(f"grp={ctx.info_name}")

    @config.command(aliases=["ls"])
    @click.pass_context
    def show(ctx):
        click.echo(f"cmd={ctx.info_name}")

    res = runner.invoke(cli, ["cfg", "ls"])
    assert res.exit_code == 0
    assert res.output.splitlines() == ["grp=cfg", "cmd=ls"]


def test_alias_collisions_raise_value_error():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm"])
    def remove():
        pass

    with pytest.raises(ValueError, match="collides"):
        @cli.command(aliases=["rm"])
        def purge():
            pass

    with pytest.raises(ValueError, match="collides"):
        @cli.command(aliases=["remove"])
        def clean():
            pass

    with pytest.raises(ValueError, match="collides"):
        @cli.command()
        def rm():
            pass


def test_alias_validation_errors():
    with pytest.raises(TypeError):
        click.Command("remove", aliases="rm")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        click.Command("remove", aliases=["remove"])
    with pytest.raises(ValueError):
        click.Command("remove", aliases=["rm", "rm"])
    with pytest.raises(ValueError):
        click.Command("remove", aliases=["  "])


def test_alias_shell_completion_lists_primary_only_and_resolves_alias():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"])
    @click.option("--force", is_flag=True)
    def remove(force):
        pass

    @cli.command(aliases=["hid"], hidden=True)
    def secret():
        pass

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    top_items = [item.value for item in comp.get_completions([], "")]
    assert "remove" in top_items
    assert "rm" not in top_items
    assert "del" not in top_items
    assert "secret" not in top_items
    assert "hid" not in top_items

    opt_items = [item.value for item in comp.get_completions(["rm"], "--")]
    assert "--force" in opt_items


def test_hidden_aliased_command_excluded_from_help():
    runner = CliRunner()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["s"], hidden=True)
    def secret():
        click.echo("hidden-ok")

    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "secret" not in help_res.output
    assert "(s)" not in help_res.output

    run_res = runner.invoke(cli, ["s"])
    assert run_res.exit_code == 0
    assert run_res.output.strip() == "hidden-ok"


def test_alias_with_token_normalize_func():
    runner = CliRunner()

    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command(aliases=["rm"])
    def remove():
        click.echo("ok")

    res = runner.invoke(cli, ["RM"])
    assert res.exit_code == 0
    assert res.output.strip() == "ok"
