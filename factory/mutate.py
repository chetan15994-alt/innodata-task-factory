"""Stage 5 (G5): AST mutation testing on solution patches inside Docker."""

from __future__ import annotations

import ast
import copy
import json
import random
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from factory.config import PATHS, load_config

_CMP_FLIP: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
}


@dataclass(frozen=True)
class Mutant:
    mutant_id: str
    operator: str
    file_path: str
    line: int
    description: str
    mutated_source: str


def parse_added_lines(patch_text: str) -> dict[str, set[int]]:
    """Return 1-based new-file line numbers added/modified per file in a unified diff."""
    added: dict[str, set[int]] = {}
    current_file: str | None = None
    new_line = 0

    for line in patch_text.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip()
            added.setdefault(current_file, set())
        elif line.startswith("@@ "):
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if m:
                new_line = int(m.group(1))
        elif current_file is not None:
            if line.startswith("+") and not line.startswith("+++"):
                added[current_file].add(new_line)
                new_line += 1
            elif line.startswith("-") and not line.startswith("---"):
                continue
            else:
                new_line += 1
    return added


def _in_added_lines(node: ast.AST, target_lines: set[int]) -> bool:
    lineno = getattr(node, "lineno", None)
    if lineno is None:
        return False
    end_lineno = getattr(node, "end_lineno", lineno) or lineno
    return any(ln in target_lines for ln in range(lineno, end_lineno + 1))


def _is_docstring_expr(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _node_by_index(tree: ast.AST, target_idx: int) -> ast.AST:
    for idx, node in enumerate(ast.walk(tree)):
        if idx == target_idx:
            return node
    raise IndexError(target_idx)


def generate_mutants_for_file(
    rel_path: str, source: str, added_lines: set[int]
) -> list[Mutant]:
    """Generate candidate AST mutants restricted to lines touched by the solution patch."""
    if not added_lines:
        return []
    base_tree = ast.parse(source, filename=rel_path)
    candidates: list[Mutant] = []

    for idx, node in enumerate(ast.walk(base_tree)):
        if not _in_added_lines(node, added_lines):
            continue

        # 1. Comparison flip
        if isinstance(node, ast.Compare):
            for op_i, op in enumerate(node.ops):
                if type(op) in _CMP_FLIP:
                    cloned = copy.deepcopy(base_tree)
                    target = _node_by_index(cloned, idx)
                    assert isinstance(target, ast.Compare)
                    new_op = _CMP_FLIP[type(op)]()
                    target.ops[op_i] = new_op
                    ast.fix_missing_locations(cloned)
                    candidates.append(
                        Mutant(
                            mutant_id="",
                            operator="cmp_flip",
                            file_path=rel_path,
                            line=node.lineno,
                            description=f"Line {node.lineno}: flip {type(op).__name__} -> {type(new_op).__name__}",
                            mutated_source=ast.unparse(cloned) + "\n",
                        )
                    )

        # 2. Boolean op swap (and <-> or)
        elif isinstance(node, ast.BoolOp):
            cloned = copy.deepcopy(base_tree)
            target = _node_by_index(cloned, idx)
            assert isinstance(target, ast.BoolOp)
            target.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            ast.fix_missing_locations(cloned)
            candidates.append(
                Mutant(
                    mutant_id="",
                    operator="bool_swap",
                    file_path=rel_path,
                    line=node.lineno,
                    description=f"Line {node.lineno}: swap {type(node.op).__name__} -> {type(target.op).__name__}",
                    mutated_source=ast.unparse(cloned) + "\n",
                )
            )

        # 3. Negate condition / delete branch body
        elif isinstance(node, ast.If):
            # Ignore `if t.TYPE_CHECKING:` blocks
            test_src = ast.unparse(node.test)
            if "TYPE_CHECKING" in test_src:
                continue
            cloned = copy.deepcopy(base_tree)
            target = _node_by_index(cloned, idx)
            assert isinstance(target, ast.If)
            target.test = ast.UnaryOp(op=ast.Not(), operand=target.test)
            ast.fix_missing_locations(cloned)
            candidates.append(
                Mutant(
                    mutant_id="",
                    operator="negate_if",
                    file_path=rel_path,
                    line=node.lineno,
                    description=f"Line {node.lineno}: negate condition `if {test_src}`",
                    mutated_source=ast.unparse(cloned) + "\n",
                )
            )
            if node.body and not (len(node.body) == 1 and isinstance(node.body[0], ast.Pass)):
                cloned2 = copy.deepcopy(base_tree)
                target2 = _node_by_index(cloned2, idx)
                assert isinstance(target2, ast.If)
                target2.body = [ast.Pass()]
                ast.fix_missing_locations(cloned2)
                candidates.append(
                    Mutant(
                        mutant_id="",
                        operator="delete_branch",
                        file_path=rel_path,
                        line=node.lineno,
                        description=f"Line {node.lineno}: replace if-body with pass",
                        mutated_source=ast.unparse(cloned2) + "\n",
                    )
                )

        # 4. Delete raise statement
        elif isinstance(node, ast.Raise):
            cloned = copy.deepcopy(base_tree)
            for parent in ast.walk(cloned):
                for field_name in ("body", "orelse", "finalbody"):
                    stmts = getattr(parent, field_name, None)
                    if isinstance(stmts, list):
                        for pos, s in enumerate(stmts):
                            if (
                                isinstance(s, ast.Raise)
                                and s.lineno == node.lineno
                                and ast.dump(s) == ast.dump(node)
                            ):
                                stmts[pos] = ast.Pass()
            ast.fix_missing_locations(cloned)
            mutated = ast.unparse(cloned) + "\n"
            if mutated != source:
                candidates.append(
                    Mutant(
                        mutant_id="",
                        operator="delete_raise",
                        file_path=rel_path,
                        line=node.lineno,
                        description=f"Line {node.lineno}: delete raise statement",
                        mutated_source=mutated,
                    )
                )

        # 5. Return None early
        elif isinstance(node, ast.Return) and node.value is not None:
            if isinstance(node.value, ast.Constant) and node.value.value is None:
                continue
            cloned = copy.deepcopy(base_tree)
            target = _node_by_index(cloned, idx)
            assert isinstance(target, ast.Return)
            target.value = ast.Constant(value=None)
            ast.fix_missing_locations(cloned)
            candidates.append(
                Mutant(
                    mutant_id="",
                    operator="return_none",
                    file_path=rel_path,
                    line=node.lineno,
                    description=f"Line {node.lineno}: replace return value with None",
                    mutated_source=ast.unparse(cloned) + "\n",
                )
            )

        # 6. Constant tweak (int / bool)
        elif isinstance(node, ast.Constant) and not isinstance(node.value, str):
            if isinstance(node.value, bool):
                new_val: Any = not node.value
            elif isinstance(node.value, int):
                new_val = 1 if node.value == 0 else node.value + 1
            else:
                continue
            cloned = copy.deepcopy(base_tree)
            target = _node_by_index(cloned, idx)
            assert isinstance(target, ast.Constant)
            target.value = new_val
            ast.fix_missing_locations(cloned)
            candidates.append(
                Mutant(
                    mutant_id="",
                    operator="const_tweak",
                    file_path=rel_path,
                    line=node.lineno,
                    description=f"Line {node.lineno}: constant {node.value!r} -> {new_val!r}",
                    mutated_source=ast.unparse(cloned) + "\n",
                )
            )

    # Deduplicate identical mutated sources deterministically
    unique: list[Mutant] = []
    seen_sources: set[str] = set()
    for m in candidates:
        if m.mutated_source not in seen_sources and m.mutated_source != source:
            seen_sources.add(m.mutated_source)
            unique.append(m)
    return unique


def select_mutants(
    all_mutants: list[Mutant], cap: int = 25, seed: int = 42
) -> list[Mutant]:
    """Deterministically sample up to `cap` mutants spread across operators."""
    ordered = sorted(
        all_mutants, key=lambda m: (m.file_path, m.line, m.operator, m.description)
    )
    if len(ordered) <= cap:
        chosen = ordered
    else:
        rng = random.Random(seed)
        # Round-robin across operator buckets first so every operator type is represented
        by_op: dict[str, list[Mutant]] = {}
        for m in ordered:
            by_op.setdefault(m.operator, []).append(m)
        for bucket in by_op.values():
            rng.shuffle(bucket)
        chosen = []
        op_keys = sorted(by_op.keys())
        while len(chosen) < cap and any(by_op.values()):
            for op in op_keys:
                if by_op[op] and len(chosen) < cap:
                    chosen.append(by_op[op].pop())

    return [
        Mutant(
            mutant_id=f"M{i:02d}",
            operator=m.operator,
            file_path=m.file_path,
            line=m.line,
            description=m.description,
            mutated_source=m.mutated_source,
        )
        for i, m in enumerate(chosen, 1)
    ]


def run_mutation_for_task(
    task_dir: Path,
    *,
    image_tag: str,
    cap: int | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """Generate and evaluate AST mutants for a task inside its Docker image."""
    cfg = load_config()
    cap = cap or int(cfg["pipeline"].get("mutation_cap", 25))
    seed = seed or int(cfg["pipeline"].get("mutation_seed", 42))
    base_commit = cfg["repo"]["base_commit"]

    patch_path = task_dir / "solution" / "solution.patch"
    patch_text = patch_path.read_text(encoding="utf-8")
    added_by_file = parse_added_lines(patch_text)

    # Apply solution.patch in a clean temporary worktree to obtain exact patched sources
    all_mutants: list[Mutant] = []
    tmp_root = PATHS.out_dir / ".tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="click-mut-", dir=tmp_root) as tmp:
        tmp_path = Path(tmp)
        wt = tmp_path / "repo"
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
            for rel_path, lines in sorted(added_by_file.items()):
                if not rel_path.endswith(".py"):
                    continue
                src_text = (wt / rel_path).read_text(encoding="utf-8")
                all_mutants.extend(generate_mutants_for_file(rel_path, src_text, lines))
        finally:
            subprocess.run(
                ["git", "-C", str(PATHS.click_repo), "worktree", "remove", "--force", str(wt)],
                check=True,
                capture_output=True,
                text=True,
            )

        chosen = select_mutants(all_mutants, cap=cap, seed=seed)
        payload = [
            {
                "id": m.mutant_id,
                "operator": m.operator,
                "file_path": m.file_path,
                "line": m.line,
                "description": m.description,
                "source": m.mutated_source,
            }
            for m in chosen
        ]
        (tmp_path / "mutants.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )

        runner_script = r"""
import json, subprocess
from pathlib import Path

subprocess.run(["git", "apply", "/solution/solution.patch"], cwd="/app", check=True)
Path("/app/tests/test_feature.py").write_text(
    Path("/tests/test_feature.py").read_text(encoding="utf-8"), encoding="utf-8"
)
f2p = json.loads(Path("/tests/fail_to_pass.json").read_text(encoding="utf-8"))
mutants = json.loads(Path("/mut/mutants.json").read_text(encoding="utf-8"))

originals = {}
results = []
for m in mutants:
    fp = Path("/app") / m["file_path"]
    if m["file_path"] not in originals:
        originals[m["file_path"]] = fp.read_text(encoding="utf-8")
    fp.write_text(m["source"], encoding="utf-8")
    try:
        try:
            proc = subprocess.run(
                ["pytest", "-q", "-p", "no:cacheprovider", "-x", *f2p],
                cwd="/app",
                capture_output=True,
                text=True,
                timeout=5,
            )
            killed = proc.returncode != 0
            exit_code = proc.returncode
            summary = ((proc.stdout + "\n" + proc.stderr).strip().splitlines()[-1:] or [""])[0]
        except subprocess.TimeoutExpired:
            killed = True
            exit_code = -1
            summary = "TimeoutExpired (5s) - mutant caused hang/infinite loop"
        results.append({
            "id": m["id"],
            "operator": m["operator"],
            "file_path": m["file_path"],
            "line": m["line"],
            "description": m["description"],
            "killed": killed,
            "exit_code": exit_code,
            "summary": summary,
        })
    finally:
        fp.write_text(originals[m["file_path"]], encoding="utf-8")

Path("/mut/results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
"""
        (tmp_path / "run_mut.py").write_text(runner_script, encoding="utf-8")

        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{(task_dir / 'solution').resolve()}:/solution:ro",
                "-v",
                f"{(task_dir / 'tests').resolve()}:/tests:ro",
                "-v",
                f"{tmp_path.resolve()}:/mut",
                image_tag,
                "python3",
                "/mut/run_mut.py",
            ],
            check=True,
        )
        results = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))

    killed = sum(1 for r in results if r["killed"])
    total = len(results)
    kill_rate = round(killed / total, 4) if total else 0.0
    survivors = [r for r in results if not r["killed"]]

    report = {
        "task_id": task_dir.name,
        "total_candidates_generated": len(all_mutants),
        "mutants_tested": total,
        "killed": killed,
        "survived": total - killed,
        "kill_rate": kill_rate,
        "threshold": float(cfg["pipeline"].get("min_mutation_kill_rate", 0.80)),
        "passed": kill_rate >= float(cfg["pipeline"].get("min_mutation_kill_rate", 0.80)),
        "survivors": survivors,
        "mutants": results,
    }

    log_dir = PATHS.logs_dir / task_dir.name
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / "mutation.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report
