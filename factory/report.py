"""Generate consolidated out/report.json and out/report.md from real artifacts."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from factory.config import PATHS, load_config
from factory.mutate import parse_added_lines


def _load_json(path: Path, default: Any = None) -> Any:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def run_report() -> dict[str, Any]:
    """Assemble out/report.json and out/report.md strictly from observed outputs."""
    cfg = load_config()
    repo_cfg = cfg["repo"]
    repo_map = _load_json(PATHS.out_dir / "repo_map.json", {})
    candidates = _load_json(PATHS.out_dir / "candidates.json", [])
    selected = _load_json(PATHS.out_dir / "selected.json", [])
    val_summary = _load_json(PATHS.out_dir / "validation_summary.json", {})
    variation = _load_json(PATHS.out_dir / "variation.json", {})
    llm_usage = _load_json(PATHS.out_dir / "llm_usage.json", {})

    rejected_entries: list[dict[str, Any]] = []
    if PATHS.rejected_dir.exists():
        for rp in sorted(PATHS.rejected_dir.glob("*.json")):
            rejected_entries.append(json.loads(rp.read_text(encoding="utf-8")))

    task_dirs = sorted(
        p for p in PATHS.tasks_dir.iterdir() if p.is_dir() and (p / "task.toml").exists()
    )

    per_task: list[dict[str, Any]] = []
    for td in task_dirs:
        tid = td.name
        patch_text = (td / "solution" / "solution.patch").read_text(encoding="utf-8")
        added_lines = sum(
            len(lines) for lines in parse_added_lines(patch_text).values()
        )
        removed_lines = sum(
            1
            for ln in patch_text.splitlines()
            if ln.startswith("-") and not ln.startswith("---")
        )
        f2p = _load_json(td / "tests" / "fail_to_pass.json", [])
        p2p = _load_json(td / "tests" / "pass_to_pass.json", [])
        val = _load_json(PATHS.logs_dir / tid / "validation.json", {})
        mut = _load_json(PATHS.logs_dir / tid / "mutation.json", {})
        gates = val.get("gates", {})

        nop_gate = gates.get("G2_nop", {})
        ora_gate = gates.get("G3_oracle", {})
        flk_gate = gates.get("G4_flakiness", {})
        build_gate = gates.get("G1_build", {})
        leak_gate = gates.get("G6_instruction_leak", {})

        per_task.append(
            {
                "task_id": tid,
                "passed_all_gates": bool(val.get("passed", False)),
                "lines_added": added_lines,
                "lines_removed": removed_lines,
                "lines_changed": added_lines + removed_lines,
                "feature_test_count": len(f2p),
                "pass_to_pass_count": len(p2p),
                "nop_reward": nop_gate.get("reward"),
                "nop_p2p_passed": nop_gate.get("p2p", {}).get("total", 0)
                - nop_gate.get("p2p", {}).get("bad", 0),
                "oracle_reward": ora_gate.get("reward"),
                "oracle_flakiness_rewards": flk_gate.get("rewards", []),
                "mutants_generated": mut.get("total_candidates_generated", 0),
                "mutants_tested": mut.get("mutants_tested", 0),
                "mutants_killed": mut.get("killed", 0),
                "mutation_kill_rate": mut.get("kill_rate", 0.0),
                "mutation_survivors": mut.get("survivors", []),
                "instruction_leak_clean": bool(leak_gate.get("passed", False)),
                "repair_rounds": val.get("repair_rounds", 0),
                "build_sec": build_gate.get("build_sec", 0.0),
                "run_sec": val.get("run_sec", 0.0),
            }
        )

    total_mutants = sum(t["mutants_tested"] for t in per_task)
    total_killed = sum(t["mutants_killed"] for t in per_task)
    overall_kill_rate = round(total_killed / total_mutants, 4) if total_mutants else 0.0
    total_wall_sec = round(
        sum(t["build_sec"] + t["run_sec"] for t in per_task), 2
    )

    venv_harbor = Path(sys.executable).parent / "harbor"
    harbor_exe = str(venv_harbor) if venv_harbor.exists() else (shutil.which("harbor") or "harbor")
    harbor_ver = subprocess.check_output([harbor_exe, "--version"], text=True).strip()

    report: dict[str, Any] = {
        "repo": repo_cfg["name"],
        "base_tag": repo_cfg["tag"],
        "base_commit": repo_cfg["base_commit"],
        "license": repo_cfg["license"],
        "harbor_version": harbor_ver,
        "click_baseline_tests": repo_cfg["baseline_tests"],
        "repo_map_stats": {
            "exports": len(repo_map.get("exports", [])),
            "modules": len(repo_map.get("modules", [])),
            "param_types": len(repo_map.get("param_types", [])),
        },
        "candidates": {
            "proposed": len(candidates),
            "rejected": [
                {
                    "id": r.get("id"),
                    "stage": r.get("stage"),
                    "reasons": r.get("reasons", [r.get("failed_gate")]),
                }
                for r in rejected_entries
            ],
            "selected": [c.get("id") for c in selected],
        },
        "tasks": per_task,
        "summary": {
            "total_tasks": len(per_task),
            "tasks_passed": sum(1 for t in per_task if t["passed_all_gates"]),
            "total_mutants_tested": total_mutants,
            "total_mutants_killed": total_killed,
            "overall_mutation_kill_rate": overall_kill_rate,
            "cross_task_passed": bool(variation.get("passed", False)),
            "total_wall_sec": total_wall_sec,
        },
        "variation": variation,
        "llm_usage": llm_usage,
    }

    PATHS.out_dir.mkdir(parents=True, exist_ok=True)
    (PATHS.out_dir / "report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )

    # Render out/report.md
    s = report["summary"]
    lines = [
        "# Innodata Task Factory report",
        "",
        f"Target repository: `{report['repo']}` at tag `{report['base_tag']}` (`{report['base_commit']}`).",
        f"Harbor version: `{report['harbor_version']}`.",
        f"Baseline click pytest suite (in container): {report['click_baseline_tests']['passed']} passed, {report['click_baseline_tests']['skipped']} skipped, {report['click_baseline_tests']['xfailed']} xfailed.",
        "",
        "## Validation summary",
        "",
        f"Tasks passed: **{s['tasks_passed']}/{s['total_tasks']}** | Overall mutation kill rate: **{s['overall_mutation_kill_rate']*100:.1f}%** ({s['total_mutants_killed']}/{s['total_mutants_tested']}) | Cross-task isolation passed: **{s['cross_task_passed']}**.",
        "",
        "| Task ID | Changed lines | Feature tests | Nop | Oracle (x3) | Kill rate | Repairs | Build (s) | Run (s) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for t in per_task:
        ora_list = ", ".join(str(r) for r in t["oracle_flakiness_rewards"]) or str(t["oracle_reward"])
        kr = f"{t['mutation_kill_rate']*100:.1f}% ({t['mutants_killed']}/{t['mutants_tested']})"
        lines.append(
            f"| `{t['task_id']}` | +{t['lines_added']}/-{t['lines_removed']} | {t['feature_test_count']} | {t['nop_reward']} | {ora_list} | {kr} | {t['repair_rounds']} | {t['build_sec']} | {t['run_sec']} |"
        )

    lines.extend(["", "## Rejected candidates", ""])
    if report["candidates"]["rejected"]:
        lines.extend(["| Candidate | Stage | Reason |", "|---|---|---|"])
        for r in report["candidates"]["rejected"]:
            reasons_txt = "; ".join(str(x) for x in r["reasons"])
            lines.append(f"| `{r['id']}` | `{r['stage']}` | {reasons_txt} |")
    else:
        lines.append("None.")

    (PATHS.out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report
