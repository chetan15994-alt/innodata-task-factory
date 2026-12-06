"""Stage 5: Execute validation gates G1-G7 with Harbor, mutation testing, and repairs."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from factory.build import build_task
from factory.config import PATHS, load_config
from factory.llm import LLMClient
from factory.mutate import run_mutation_for_task
from factory.repair import attempt_repair
from factory.variation import run_variation_check


def _harbor_bin() -> str:
    venv_harbor = Path(sys.executable).parent / "harbor"
    if venv_harbor.exists():
        return str(venv_harbor)
    found = shutil.which("harbor")
    if found:
        return found
    raise FileNotFoundError("Could not locate 'harbor' CLI binary")


def _run_harbor(
    task_dir: Path, *, agent: str, attempts: int, jobs_dir: Path
) -> tuple[subprocess.CompletedProcess[str], list[dict[str, Any]]]:
    if jobs_dir.exists():
        shutil.rmtree(jobs_dir)
    jobs_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        _harbor_bin(),
        "run",
        "-p",
        str(task_dir),
        "-a",
        agent,
        "-k",
        str(attempts),
        "-o",
        str(jobs_dir),
        "--no-delete",
        "-y",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)

    trials: list[dict[str, Any]] = []
    # Find trial result.json files under jobs_dir/<job_id>/<trial_id>/result.json
    for res_file in sorted(jobs_dir.glob("*/*/result.json")):
        trial_dir = res_file.parent
        data = json.loads(res_file.read_text(encoding="utf-8"))
        vr = data.get("verifier_result") or {}
        rewards = vr.get("rewards") or {}
        reward = rewards.get("reward")
        stdout_file = trial_dir / "verifier" / "test-stdout.txt"
        test_stdout = (
            stdout_file.read_text(encoding="utf-8", errors="replace")
            if stdout_file.exists()
            else ""
        )
        trials.append(
            {
                "trial_dir": str(trial_dir),
                "reward": reward,
                "exception_info": data.get("exception_info"),
                "test_stdout": test_stdout,
            }
        )
    return proc, trials


def check_instruction_leak(task_dir: Path) -> dict[str, Any]:
    """Gate G6: verify instruction.md leaks neither test names nor solution body lines."""
    instruction = (task_dir / "instruction.md").read_text(encoding="utf-8")
    test_src = (task_dir / "tests" / "test_feature.py").read_text(encoding="utf-8")
    patch_text = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")

    tree = ast.parse(test_src)
    test_names = [
        n.name
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
    ]
    leaked_tests = [name for name in test_names if name in instruction]

    leaked_body_lines: list[str] = []
    for raw in patch_text.splitlines():
        if not raw.startswith("+") or raw.startswith("+++"):
            continue
        code_line = raw[1:].strip()
        if (
            len(code_line) < 24
            or code_line.startswith(("#", "def ", "class ", "from ", "import ", '"', "'", "@"))
            or code_line in ("pass", "return None")
            or re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*\s*:", code_line)
        ):
            continue
        if code_line in instruction:
            leaked_body_lines.append(code_line)

    passed = not leaked_tests and not leaked_body_lines
    return {
        "passed": passed,
        "leaked_test_names": leaked_tests,
        "leaked_body_lines": leaked_body_lines,
    }


def _extract_summary_counts(test_stdout: str) -> tuple[dict[str, int], dict[str, Any]]:
    p2p: dict[str, int] = {}
    f2p: dict[str, Any] = {}
    m_p2p = re.search(r"P2P_SUMMARY:\s+total=(\d+)\s+bad=(\d+)", test_stdout)
    if m_p2p:
        p2p = {"total": int(m_p2p.group(1)), "bad": int(m_p2p.group(2))}
    m_f2p = re.search(
        r"F2P_SUMMARY:\s+total=(\d+)\s+passed=(\d+)\s+reward=([0-9.]+)", test_stdout
    )
    if m_f2p:
        f2p = {
            "total": int(m_f2p.group(1)),
            "passed": int(m_f2p.group(2)),
            "reward": float(m_f2p.group(3)),
        }
    return p2p, f2p


def validate_single_task(
    task_dir: Path,
    *,
    llm: LLMClient | None = None,
    allow_repair: bool = True,
    run_mutation: bool = True,
) -> tuple[bool, dict[str, Any]]:
    """Run Gates G1-G6 for a single task with optional repair loop."""
    cfg = load_config()
    max_repairs = int(cfg["pipeline"].get("max_repair_rounds", 2)) if allow_repair else 0
    flakiness_runs = int(cfg["pipeline"].get("flakiness_runs", 3))
    task_id = task_dir.name
    image_tag = f"harbor-task-{task_id}"
    log_dir = PATHS.logs_dir / task_id
    log_dir.mkdir(parents=True, exist_ok=True)

    repair_rounds_used = 0
    last_report: dict[str, Any] = {}

    for attempt in range(max_repairs + 1):
        t_start = time.monotonic()
        gates: dict[str, Any] = {}
        failed_gate: str | None = None
        failure_log = ""

        # G1: docker build + harbor lint
        t_build0 = time.monotonic()
        build_proc = subprocess.run(
            ["docker", "build", "-t", image_tag, str(task_dir / "environment")],
            capture_output=True,
            text=True,
        )
        build_sec = round(time.monotonic() - t_build0, 2)
        lint_proc = subprocess.run(
            [_harbor_bin(), "lint", str(task_dir)],
            capture_output=True,
            text=True,
        )
        g1_ok = build_proc.returncode == 0 and lint_proc.returncode == 0
        gates["G1_build"] = {
            "passed": g1_ok,
            "build_sec": build_sec,
            "lint_returncode": lint_proc.returncode,
            "lint_output": (lint_proc.stdout + lint_proc.stderr).strip(),
        }
        if not g1_ok:
            failed_gate = "G1_build"
            failure_log = build_proc.stdout + "\n" + build_proc.stderr + "\n" + lint_proc.stdout + lint_proc.stderr
        else:
            # G2: Harbor nop
            nop_cmd_str = (
                f"harbor run -p tasks/{task_id} -a nop -k 1 "
                f"-o out/runs/{task_id}/nop --no-delete -y"
            )
            nop_proc, nop_trials = _run_harbor(
                task_dir,
                agent="nop",
                attempts=1,
                jobs_dir=PATHS.runs_dir / task_id / "nop",
            )
            nop_reward = nop_trials[0]["reward"] if nop_trials else None
            nop_stdout = nop_trials[0]["test_stdout"] if nop_trials else ""
            nop_p2p, nop_f2p = _extract_summary_counts(nop_stdout)
            g2_ok = (
                nop_proc.returncode == 0
                and len(nop_trials) == 1
                and nop_reward == 0.0
                and nop_p2p.get("total", 0) > 0
                and nop_p2p.get("bad", 1) == 0
                and nop_f2p.get("total", 0) > 0
                and nop_f2p.get("passed", 1) == 0
            )
            gates["G2_nop"] = {
                "passed": g2_ok,
                "reward": nop_reward,
                "p2p": nop_p2p,
                "f2p": nop_f2p,
            }
            if not g2_ok:
                failed_gate = "G2_nop"
                failure_log = nop_proc.stdout + "\n" + nop_proc.stderr + "\n" + nop_stdout

        if failed_gate is None:
            # G3: Harbor oracle
            ora_cmd_str = (
                f"harbor run -p tasks/{task_id} -a oracle -k 1 "
                f"-o out/runs/{task_id}/oracle --no-delete -y"
            )
            ora_proc, ora_trials = _run_harbor(
                task_dir,
                agent="oracle",
                attempts=1,
                jobs_dir=PATHS.runs_dir / task_id / "oracle",
            )
            ora_reward = ora_trials[0]["reward"] if ora_trials else None
            ora_stdout = ora_trials[0]["test_stdout"] if ora_trials else ""
            ora_p2p, ora_f2p = _extract_summary_counts(ora_stdout)
            g3_ok = (
                ora_proc.returncode == 0
                and len(ora_trials) == 1
                and ora_reward == 1.0
                and ora_p2p.get("total", 0) > 0
                and ora_p2p.get("bad", 1) == 0
                and ora_f2p.get("total", 0) > 0
                and ora_f2p.get("passed", 0) == ora_f2p.get("total", 0)
            )
            gates["G3_oracle"] = {
                "passed": g3_ok,
                "reward": ora_reward,
                "p2p": ora_p2p,
                "f2p": ora_f2p,
            }

            # Save judge command evidence log
            judge_log = (
                f"$ {nop_cmd_str}\n{nop_proc.stdout}\n{nop_proc.stderr}\n"
                f"--- nop verifier stdout ---\n{nop_stdout}\n\n"
                f"$ {ora_cmd_str}\n{ora_proc.stdout}\n{ora_proc.stderr}\n"
                f"--- oracle verifier stdout ---\n{ora_stdout}\n"
            )
            (log_dir / "judge_commands.txt").write_text(judge_log, encoding="utf-8")

            if not g3_ok:
                failed_gate = "G3_oracle"
                failure_log = ora_proc.stdout + "\n" + ora_proc.stderr + "\n" + ora_stdout

        if failed_gate is None:
            # G4: Flakiness (3 oracle runs)
            flk_proc, flk_trials = _run_harbor(
                task_dir,
                agent="oracle",
                attempts=flakiness_runs,
                jobs_dir=PATHS.runs_dir / task_id / "flakiness",
            )
            flk_rewards = [t["reward"] for t in flk_trials]
            g4_ok = (
                flk_proc.returncode == 0
                and len(flk_rewards) == flakiness_runs
                and all(r == 1.0 for r in flk_rewards)
            )
            gates["G4_flakiness"] = {
                "passed": g4_ok,
                "runs": flakiness_runs,
                "rewards": flk_rewards,
            }
            if not g4_ok:
                failed_gate = "G4_flakiness"
                failure_log = flk_proc.stdout + "\n" + flk_proc.stderr

        if failed_gate is None and run_mutation:
            # G5: Mutation testing
            mut_report = run_mutation_for_task(task_dir, image_tag=image_tag)
            gates["G5_mutation"] = {
                "passed": mut_report["passed"],
                "mutants_tested": mut_report["mutants_tested"],
                "killed": mut_report["killed"],
                "kill_rate": mut_report["kill_rate"],
            }
            if not mut_report["passed"]:
                failed_gate = "G5_mutation"
                failure_log = json.dumps(mut_report["survivors"], indent=2)

        if failed_gate is None:
            # G6: Instruction leak check
            leak_report = check_instruction_leak(task_dir)
            gates["G6_instruction_leak"] = leak_report
            if not leak_report["passed"]:
                failed_gate = "G6_instruction_leak"
                failure_log = json.dumps(leak_report, indent=2)

        run_sec = round(time.monotonic() - t_start, 2)
        last_report = {
            "task_id": task_id,
            "image_tag": image_tag,
            "passed": failed_gate is None,
            "failed_gate": failed_gate,
            "repair_rounds": repair_rounds_used,
            "run_sec": run_sec,
            "gates": gates,
        }
        (log_dir / "validation.json").write_text(
            json.dumps(last_report, indent=2) + "\n", encoding="utf-8"
        )

        if failed_gate is None:
            return True, last_report

        if attempt < max_repairs and llm is not None:
            repair_rounds_used += 1
            attempt_repair(
                task_dir,
                gate=failed_gate,
                failure_log=failure_log,
                round_num=repair_rounds_used,
                llm=llm,
            )
        else:
            break

    return False, last_report


def _reject_task_stage5(task_dir: Path, report: dict[str, Any]) -> None:
    PATHS.rejected_dir.mkdir(parents=True, exist_ok=True)
    entry = {
        "id": task_dir.name,
        "stage": "validate",
        "failed_gate": report.get("failed_gate"),
        "repair_rounds": report.get("repair_rounds"),
        "validation": report,
    }
    (PATHS.rejected_dir / f"{task_dir.name}_stage5.json").write_text(
        json.dumps(entry, indent=2) + "\n", encoding="utf-8"
    )
    shutil.rmtree(task_dir, ignore_errors=True)


def run_validate(
    *,
    llm: LLMClient | None = None,
    task_filter: str | None = None,
    allow_repair: bool = False,
    run_mutation: bool = True,
    run_cross_task: bool = True,
) -> dict[str, Any]:
    """Validate all tasks in tasks/ through G1-G7."""
    task_dirs = sorted(
        p for p in PATHS.tasks_dir.iterdir() if p.is_dir() and (p / "task.toml").exists()
    )
    if task_filter:
        task_dirs = [p for p in task_dirs if p.name == task_filter]
        if not task_dirs:
            raise FileNotFoundError(f"Task {task_filter!r} not found in {PATHS.tasks_dir}")

    backups_path = PATHS.out_dir / "backups.json"
    backups: list[dict[str, Any]] = (
        json.loads(backups_path.read_text(encoding="utf-8")) if backups_path.exists() else []
    )

    results: dict[str, Any] = {}
    validated_dirs: list[Path] = []
    image_tags: dict[str, str] = {}

    for td in task_dirs:
        ok, rep = validate_single_task(
            td, llm=llm, allow_repair=allow_repair, run_mutation=run_mutation
        )
        if not ok and allow_repair and llm is not None and backups:
            _reject_task_stage5(td, rep)
            while backups:
                promo = backups.pop(0)["candidate"]
                new_td = build_task(promo, llm=llm)
                ok2, rep2 = validate_single_task(
                    new_td, llm=llm, allow_repair=True, run_mutation=run_mutation
                )
                if ok2:
                    validated_dirs.append(new_td)
                    image_tags[new_td.name] = rep2["image_tag"]
                    results[new_td.name] = rep2
                    break
                _reject_task_stage5(new_td, rep2)
        else:
            results[td.name] = rep
            if ok:
                validated_dirs.append(td)
                image_tags[td.name] = rep["image_tag"]

    variation_res: dict[str, Any] | None = None
    if run_cross_task and len(validated_dirs) >= 2 and not task_filter:
        variation_res = run_variation_check(validated_dirs, image_tags=image_tags)

    summary = {
        "tasks_validated": len(results),
        "tasks_passed": sum(1 for r in results.values() if r["passed"]),
        "results": results,
        "variation": variation_res,
    }
    if not task_filter:
        (PATHS.out_dir / "validation_summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )
    return summary
