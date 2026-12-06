"""Stage 5 (G7): Structural variation matrix and 5x5 cross-task verification."""

from __future__ import annotations

import ast
import json
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from factory.config import PATHS, load_config
from factory.mutate import parse_added_lines


def _analyze_task_patch(task_dir: Path, base_commit: str) -> dict[str, Any]:
    patch_path = task_dir / "solution" / "solution.patch"
    patch_text = patch_path.read_text(encoding="utf-8")
    added_by_file = parse_added_lines(patch_text)

    lines_added = 0
    lines_removed = 0
    for line in patch_text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            lines_added += 1
        elif line.startswith("-") and not line.startswith("---"):
            lines_removed += 1

    all_files = sorted(added_by_file.keys())
    non_init = [f for f in all_files if not f.endswith("__init__.py")]
    primary_file = non_init[0] if non_init else (all_files[0] if all_files else "")

    public_symbols: set[str] = set()
    error_types: set[str] = set()

    with tempfile.TemporaryDirectory(prefix="click-var-") as tmp:
        wt = Path(tmp) / "repo"
        subprocess.run(
            ["git", "-C", str(PATHS.click_repo), "worktree", "add", "--detach", str(wt), base_commit],
            check=True,
            capture_output=True,
            text=True,
        )
        try:
            subprocess.run(
                ["git", "-C", str(wt), "apply", str(patch_path.resolve())],
                check=True,
                capture_output=True,
                text=True,
            )
            for rel, line_nums in added_by_file.items():
                if not rel.endswith(".py"):
                    continue
                src = (wt / rel).read_text(encoding="utf-8")
                tree = ast.parse(src, filename=rel)
                # Extract public classes, exports, new public methods, and new public parameters
                for node in tree.body:
                    if isinstance(node, ast.ImportFrom) and rel.endswith("__init__.py"):
                        if getattr(node, "lineno", None) in line_nums:
                            for a in node.names:
                                public_symbols.add(f"click.{a.asname or a.name}")
                    elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                        if node.lineno in line_nums:
                            public_symbols.add(node.name)
                        else:
                            for item in node.body:
                                if isinstance(item, ast.FunctionDef) and (
                                    item.name == "__init__" or not item.name.startswith("_")
                                ):
                                    if item.lineno in line_nums and item.name != "__init__":
                                        public_symbols.add(f"{node.name}.{item.name}")
                                        continue
                                    for arg in (
                                        *item.args.posonlyargs,
                                        *item.args.args,
                                        *item.args.kwonlyargs,
                                    ):
                                        if (
                                            arg.arg not in ("self", "cls")
                                            and getattr(arg, "lineno", None) in line_nums
                                        ):
                                            if item.name == "__init__":
                                                public_symbols.add(f"{node.name}.{arg.arg}")
                                            else:
                                                public_symbols.add(
                                                    f"{node.name}.{item.name}(..., {arg.arg})"
                                                )
                    elif (
                        isinstance(node, ast.FunctionDef)
                        and not node.name.startswith("_")
                        and node.lineno in line_nums
                    ):
                        public_symbols.add(node.name)

                for node in ast.walk(tree):
                    ln = getattr(node, "lineno", None)
                    if ln not in line_nums:
                        continue
                    if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                        if isinstance(node.exc.func, ast.Name):
                            error_types.add(node.exc.func.id)
                        elif isinstance(node.exc.func, ast.Attribute):
                            error_types.add(node.exc.func.attr)
                    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                        if node.func.attr == "fail":
                            if isinstance(node.func.value, ast.Name) and node.func.value.id == "self":
                                error_types.add("BadParameter")
                            else:
                                error_types.add("UsageError(ctx.fail)")
        finally:
            subprocess.run(
                ["git", "-C", str(PATHS.click_repo), "worktree", "remove", "--force", str(wt)],
                check=True,
                capture_output=True,
                text=True,
            )

    # Read category from task.toml
    toml_text = (task_dir / "task.toml").read_text(encoding="utf-8")
    cat_match = re.search(r'^category\s*=\s*"([^"]+)"', toml_text, flags=re.MULTILINE)
    category = cat_match.group(1) if cat_match else "unknown"

    return {
        "task_id": task_dir.name,
        "category": category,
        "primary_file": primary_file,
        "all_files": all_files,
        "public_symbols_added": sorted(public_symbols),
        "error_types_raised": sorted(error_types),
        "lines_added": lines_added,
        "lines_removed": lines_removed,
    }


def run_variation_check(
    task_dirs: list[Path], *, image_tags: dict[str, str]
) -> dict[str, Any]:
    """Compute variation table and execute the NxN cross-task feature test grid."""
    cfg = load_config()
    base_commit = cfg["repo"]["base_commit"]

    rows = [_analyze_task_patch(td, base_commit) for td in task_dirs]
    task_ids = [td.name for td in task_dirs]
    grid: dict[str, dict[str, float]] = {tid: {} for tid in task_ids}

    tmp_root = PATHS.out_dir / ".tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="click-xcheck-", dir=tmp_root) as tmp:
        tmp_path = Path(tmp)
        for sol_td in task_dirs:
            sol_id = sol_td.name
            runner = r"""
import json, subprocess, xml.etree.ElementTree as ET
from pathlib import Path

subprocess.run(["git", "apply", "/sol/solution.patch"], cwd="/app", check=True)
tasks = json.loads(Path("/x/tasks.json").read_text(encoding="utf-8"))
scores = {}
for tid in tasks:
    test_src = Path(f"/x/{tid}/test_feature.py").read_text(encoding="utf-8")
    f2p = json.loads(Path(f"/x/{tid}/fail_to_pass.json").read_text(encoding="utf-8"))
    Path("/app/tests/test_feature.py").write_text(test_src, encoding="utf-8")
    xml_out = f"/tmp/{tid}.xml"
    proc = subprocess.run(
        ["pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={xml_out}", *f2p],
        cwd="/app",
        capture_output=True,
        text=True,
    )
    if proc.returncode not in (0, 1) or not Path(xml_out).exists():
        scores[tid] = 0.0
        continue
    cases = list(ET.parse(xml_out).getroot().iter("testcase"))
    if not cases:
        scores[tid] = 0.0
        continue
    passed = sum(
        1 for tc in cases
        if tc.find("failure") is None and tc.find("error") is None and tc.find("skipped") is None
    )
    scores[tid] = round(passed / len(cases), 4)
Path(f"/x/scores_{tasks.index(%r)}.json").write_text(json.dumps(scores), encoding="utf-8")
""" % sol_id
            stage_dir = tmp_path / f"run_{sol_id}"
            stage_dir.mkdir(parents=True, exist_ok=True)
            (stage_dir / "tasks.json").write_text(json.dumps(task_ids), encoding="utf-8")
            (stage_dir / "run_x.py").write_text(runner, encoding="utf-8")
            for td in task_dirs:
                t_sub = stage_dir / td.name
                t_sub.mkdir(exist_ok=True)
                (t_sub / "test_feature.py").write_text(
                    (td / "tests" / "test_feature.py").read_text(encoding="utf-8"),
                    encoding="utf-8",
                )
                (t_sub / "fail_to_pass.json").write_text(
                    (td / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"),
                    encoding="utf-8",
                )

            subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-v",
                    f"{(sol_td / 'solution').resolve()}:/sol:ro",
                    "-v",
                    f"{stage_dir.resolve()}:/x",
                    image_tags[sol_id],
                    "python3",
                    "/x/run_x.py",
                ],
                check=True,
            )
            scores_file = stage_dir / f"scores_{task_ids.index(sol_id)}.json"
            grid[sol_id] = json.loads(scores_file.read_text(encoding="utf-8"))

    diagonal_ok = all(grid[t][t] == 1.0 for t in task_ids)
    off_diagonal_ok = all(
        grid[s][t] < 1.0 for s in task_ids for t in task_ids if s != t
    )

    result = {
        "tasks": rows,
        "cross_task_grid": grid,
        "diagonal_all_one": diagonal_ok,
        "off_diagonal_all_lt_one": off_diagonal_ok,
        "passed": diagonal_ok and off_diagonal_ok,
    }

    PATHS.out_dir.mkdir(parents=True, exist_ok=True)
    (PATHS.out_dir / "variation.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )

    # Emit readable variation_matrix.md
    md_lines = [
        "# Variation matrix and cross-task isolation",
        "",
        "## Structural variation across tasks",
        "",
        "| Task ID | Category | Primary file | Public symbols | Error types | Lines (+ / -) |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        syms = ", ".join(f"`{s}`" for s in r["public_symbols_added"]) or "-"
        errs = ", ".join(f"`{e}`" for e in r["error_types_raised"]) or "-"
        md_lines.append(
            f"| `{r['task_id']}` | `{r['category']}` | `{r['primary_file']}` | {syms} | {errs} | +{r['lines_added']} / -{r['lines_removed']} |"
        )

    md_lines.extend(
        [
            "",
            "## Cross-task feature test grid (solution row vs test suite column)",
            "",
            "| Solution \\ Tests | " + " | ".join(f"`{t}`" for t in task_ids) + " |",
            "|---|" + "|".join("---" for _ in task_ids) + "|",
        ]
    )
    for s in task_ids:
        vals = " | ".join(f"{grid[s][t]:.2f}" for t in task_ids)
        md_lines.append(f"| `{s}` | {vals} |")

    (PATHS.out_dir / "variation_matrix.md").write_text(
        "\n".join(md_lines) + "\n", encoding="utf-8"
    )
    return result
