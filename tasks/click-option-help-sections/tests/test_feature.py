import pytest

import click
from click.testing import CliRunner


def test_help_sections_ordering_and_grouping():
    runner = CliRunner()

    @click.command()
    @click.option("--host", help="Server host.", help_section="Network")
    @click.option("--verbose", is_flag=True, help="Verbose logging.")
    @click.option("--format", "fmt", help="Output format.", help_section="Output")
    @click.option("--port", type=int, help="Server port.", help_section="Network")
    def cli(host, verbose, fmt, port):
        pass

    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0

    idx_net = res.output.index("Network:")
    idx_opts = res.output.index("Options:")
    idx_out = res.output.index("Output:")
    assert idx_net < idx_opts < idx_out

    net_block = res.output[idx_net:idx_opts]
    assert "--host TEXT" in net_block
    assert "--port INTEGER" in net_block
    assert net_block.index("--host") < net_block.index("--port")
    assert "--verbose" in res.output[idx_opts:idx_out]
    assert "--help" in res.output[idx_opts:idx_out]
    assert "--format TEXT" in res.output[idx_out:]


def test_help_sections_all_custom_omits_default_options_when_no_help():
    @click.command(add_help_option=False)
    @click.option("--host", help="Host.", help_section="Network")
    @click.option("--format", "fmt", help="Format.", help_section="Output")
    def cli(host, fmt):
        pass

    with click.Context(cli) as ctx:
        text = cli.get_help(ctx)
    assert "Options:" not in text
    assert "Network:" in text
    assert "Output:" in text


def test_help_sections_hidden_only_section_is_omitted():
    runner = CliRunner()

    @click.command()
    @click.option("--secret", hidden=True, help_section="Internal")
    @click.option("--port", type=int, help="Port.", help_section="Network")
    def cli(secret, port):
        pass

    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "Internal:" not in res.output
    assert "Network:" in res.output


def test_help_sections_hidden_and_visible_in_same_section():
    runner = CliRunner()

    @click.command()
    @click.option("--internal-host", hidden=True, help_section="Network")
    @click.option("--host", help="Public host.", help_section="Network")
    def cli(internal_host, host):
        pass

    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "Network:" in res.output
    assert "--host TEXT" in res.output
    assert "--internal-host" not in res.output


def test_help_sections_works_on_group_before_commands():
    runner = CliRunner()

    @click.group()
    @click.option("--endpoint", help="API endpoint.", help_section="Connection")
    @click.option("--debug", is_flag=True, help="Debug mode.")
    def cli(endpoint, debug):
        pass

    @cli.command(help="Show status.")
    def status():
        pass

    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert res.output.index("Connection:") < res.output.index("Options:") < res.output.index("Commands:")
    assert "--endpoint TEXT" in res.output


def test_help_sections_invalid_values_raise():
    with pytest.raises(ValueError, match="non-empty"):
        click.Option(["--a"], help_section="")
    with pytest.raises(ValueError, match="non-empty"):
        click.Option(["--a"], help_section="   ")
    with pytest.raises(ValueError, match="non-empty"):
        click.Option(["--a"], help_section=123)  # type: ignore[arg-type]


def test_help_sections_default_none_matches_standard_help():
    runner = CliRunner()

    @click.command()
    @click.option("--alpha", help="Alpha opt.")
    @click.option("--beta", help="Beta opt.", help_section=None)
    def cli_a(alpha, beta):
        pass

    @click.command()
    @click.option("--alpha", help="Alpha opt.")
    @click.option("--beta", help="Beta opt.")
    def cli_b(alpha, beta):
        pass

    with click.Context(cli_a, info_name="cli") as ctx_a, click.Context(cli_b, info_name="cli") as ctx_b:
        assert cli_a.get_help(ctx_a) == cli_b.get_help(ctx_b)


def test_help_formatter_write_option_sections_direct():
    fmt = click.HelpFormatter(width=60)
    fmt.write_option_sections(
        {
            "Network": [("--host TEXT", "Host name.")],
            "Empty": [],
            "Auth": [("--token TEXT", "API token.")],
        }
    )
    out = fmt.getvalue()
    assert "Network:" in out
    assert "Empty:" not in out
    assert "Auth:" in out
