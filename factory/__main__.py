"""CLI entry point: python -m factory {analyze,propose,select,build,validate,report,all}."""

from __future__ import annotations

import argparse
import sys

from rich.console import Console
from rich.table import Table

from factory.analyze import run_analyze
from factory.build import run_build
from factory.llm import LLMClient
from factory.propose import run_propose
from factory.report import run_report
from factory.select import run_select
from factory.validate import run_validate

console = Console()


def _print_report_table(report: dict) -> None:
    table = Table(title="Innodata Task Factory Results")
    table.add_column("Task ID", style="cyan")
    table.add_column("Nop", justify="right")
    table.add_column("Oracle x3", justify="right")
    table.add_column("Kill Rate", justify="right")
    table.add_column("Features", justify="right")
    table.add_column("Status", style="green")

    for t in report["tasks"]:
        flk = "/".join(str(x) for x in t["oracle_flakiness_rewards"])
        kr = f"{t['mutation_kill_rate']*100:.1f}% ({t['mutants_killed']}/{t['mutants_tested']})"
        status = "PASS" if t["passed_all_gates"] else "FAIL"
        table.add_row(
            t["task_id"],
            str(t["nop_reward"]),
            flk or str(t["oracle_reward"]),
            kr,
            str(t["feature_test_count"]),
            status,
        )
    console.print(table)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="factory", description="Self-checking Harbor task factory for pallets/click")
    parser.add_argument(
        "stage",
        choices=["analyze", "propose", "select", "build", "validate", "report", "all"],
        help="Pipeline stage to execute",
    )
    parser.add_argument("--replay", action="store_true", help="Replay strictly from cache/llm without API keys")
    parser.add_argument("--refresh-cache", action="store_true", help="Bypass cached LLM responses and call provider API")
    parser.add_argument("--task", default=None, help="Filter validation to a single task ID")
    parser.add_argument("--no-repair", action="store_true", help="Disable automated repair loop during validation")
    parser.add_argument("--skip-mutation", action="store_true", help="Skip G5 mutation gate during validate")
    parser.add_argument("--skip-cross-task", action="store_true", help="Skip G7 cross-task check during validate")

    args = parser.parse_args(argv)
    llm = LLMClient(replay=args.replay, refresh_cache=args.refresh_cache)
    exit_code = 0

    if args.stage in ("analyze", "all"):
        console.rule("[bold]Stage 1: Analyze repository[/bold]")
        rm = run_analyze()
        console.print(
            f"Mapped {len(rm['exports'])} exports and {len(rm['modules'])} modules at {rm['base_commit'][:10]}"
        )

    if args.stage in ("propose", "all"):
        console.rule("[bold]Stage 2: Propose candidates[/bold]")
        cands = run_propose(llm=llm)
        console.print(f"Proposed {len(cands)} candidates -> out/candidates.json")

    if args.stage in ("select", "all"):
        console.rule("[bold]Stage 3: Upstream filter and diversity select[/bold]")
        sel = run_select()
        console.print(
            f"Selected {len(sel['selected'])} tasks ({len(sel['rejected'])} rejected at upstream check) -> out/selection.md"
        )

    if args.stage in ("build", "all"):
        console.rule("[bold]Stage 4: Build task packages[/bold]")
        built = run_build(llm=llm)
        console.print(f"Built {len(built)} Harbor task packages under tasks/")

    if args.stage in ("validate", "all"):
        console.rule("[bold]Stage 5: Validate gates G1-G7[/bold]")
        val = run_validate(
            llm=None if args.replay else llm,
            task_filter=args.task,
            allow_repair=not args.replay and not args.no_repair,
            run_mutation=not args.skip_mutation,
            run_cross_task=not args.skip_cross_task,
        )
        console.print(
            f"Validated {val['tasks_passed']}/{val['tasks_validated']} tasks"
        )
        if val["tasks_validated"] == 0 or val["tasks_passed"] < val["tasks_validated"]:
            exit_code = 1

    if args.stage in ("report", "all") or (args.stage == "validate" and args.task is None):
        console.rule("[bold]Stage 6: Generate report[/bold]")
        if llm.ledger.entries:
            llm.write_usage_report()
        rep = run_report()
        _print_report_table(rep)

    if llm.ledger.entries and args.stage != "report" and not (args.stage == "validate" and args.task is None):
        llm.write_usage_report()

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
