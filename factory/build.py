"""Stage 4: Build Harbor 0.25 task packages from selected candidates."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from factory.config import PATHS, load_config
from factory.llm import LLMClient, strip_json_fences


def _strip_code_fences(text: str, lang: str = "") -> str:
    stripped = text.strip()
    pattern = rf"^```(?:{re.escape(lang)}|[a-zA-Z0-9_-]*)?\s*\n(.*?)\n```$"
    match = re.match(pattern, stripped, flags=re.DOTALL)
    return match.group(1).strip() + "\n" if match else stripped + "\n"


def _validate_rel_path(rel_path: str) -> Path:
    p = Path(rel_path)
    if not rel_path or p.is_absolute() or ".." in p.parts or ".git" in p.parts:
        raise ValueError(f"Unsafe modified file path rejected: {rel_path!r}")
    return p


def make_git_patch(
    click_dir: Path, base_commit: str, modified_files: dict[str, str]
) -> str:
    """Apply full replacement files to a clean checkout at base_commit and return git diff."""
    validated_paths = {rel: _validate_rel_path(rel) for rel in modified_files}
    with tempfile.TemporaryDirectory(prefix="click-patch-") as tmp:
        wt = Path(tmp) / "repo"
        subprocess.run(
            ["git", "-C", str(click_dir), "worktree", "add", "--detach", str(wt), base_commit],
            check=True,
            capture_output=True,
            text=True,
        )
        try:
            for rel_path, content in modified_files.items():
                dest = wt / validated_paths[rel_path]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")
            subprocess.run(["git", "-C", str(wt), "add", "-N", "."], check=True)
            diff = subprocess.check_output(
                ["git", "-C", str(wt), "diff", "--no-color"],
                text=True,
            )
        finally:
            subprocess.run(
                ["git", "-C", str(click_dir), "worktree", "remove", "--force", str(wt)],
                check=True,
                capture_output=True,
                text=True,
            )
    if not diff.strip():
        raise RuntimeError("Generated empty git diff patch")
    return diff


def extract_test_ids(test_source: str, test_rel_path: str = "tests/test_feature.py") -> list[str]:
    """Parse test_feature.py via AST and return fail_to_pass node IDs."""
    tree = ast.parse(test_source, filename=test_rel_path)
    ids: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            ids.append(f"{test_rel_path}::{node.name}")
    if not ids:
        raise ValueError(f"No test_* functions found in {test_rel_path}")
    return ids


def _render_dockerfile(base_image: str, base_commit: str) -> str:
    return (
        f"FROM {base_image}\n\n"
        "RUN apt-get update && apt-get install -y --no-install-recommends git less \\\n"
        "    && rm -rf /var/lib/apt/lists/*\n\n"
        "WORKDIR /app\n"
        "RUN git clone https://github.com/pallets/click.git /app \\\n"
        f"    && git checkout {base_commit} \\\n"
        "    && pip install --no-cache-dir -e . pytest==9.2.0\n"
    )


def _render_task_toml(candidate: dict[str, Any], cfg: dict[str, Any]) -> str:
    repo_cfg = cfg["repo"]
    pipe_cfg = cfg["pipeline"]
    task_id = candidate["id"]
    desc = candidate["title"].replace('"', '\\"')
    return (
        'schema_version = "1.4"\n\n'
        "[task]\n"
        f'name = "chetan15994-alt/{task_id}"\n'
        'version = "1.0.0"\n'
        f'description = "{desc}"\n\n'
        "[metadata]\n"
        f'name = "{task_id}"\n'
        f'repo = "{repo_cfg["url"]}"\n'
        f'base_commit = "{repo_cfg["base_commit"]}"\n'
        f'base_tag = "{repo_cfg["tag"]}"\n'
        'language = "python"\n'
        f'license = "{repo_cfg["license"]}"\n'
        f'category = "{candidate["category"]}"\n'
        'difficulty = "medium"\n'
        'generator = "innodata-task-factory/1.0.0"\n\n'
        "[metadata.harbor.lint]\n"
        'ignore = ["shared-verifier"]\n\n'
        "[verifier]\n"
        f'timeout_sec = {float(pipe_cfg["task_timeout_verifier_sec"])}\n'
        'environment_mode = "shared"\n\n'
        "[agent]\n"
        f'timeout_sec = {float(pipe_cfg["task_timeout_agent_sec"])}\n\n'
        "[environment]\n"
        "build_timeout_sec = 600.0\n"
        'workdir = "/app"\n'
    )


def _render_solve_sh() -> str:
    return (
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "cd /app\n"
        "git apply /solution/solution.patch\n"
    )


def _render_test_sh() -> str:
    return r"""#!/bin/bash
set -u

cd /app
mkdir -p /logs/verifier

cp /tests/test_feature.py /app/tests/test_feature.py

python3 - <<'PY'
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

reward_path = Path("/logs/verifier/reward.txt")

try:
    p2p_ids = json.loads(Path("/tests/pass_to_pass.json").read_text(encoding="utf-8"))
    f2p_ids = json.loads(Path("/tests/fail_to_pass.json").read_text(encoding="utf-8"))

    p2p_proc = subprocess.run(
        ["pytest", "-q", "-p", "no:cacheprovider", "--junitxml=/tmp/p2p.xml", *p2p_ids],
        cwd="/app",
    )
    f2p_proc = subprocess.run(
        ["pytest", "-v", "-rA", "-p", "no:cacheprovider", "--junitxml=/tmp/f2p.xml", *f2p_ids],
        cwd="/app",
    )

    if p2p_proc.returncode not in (0, 1) or f2p_proc.returncode not in (0, 1):
        reward_path.write_text("0.0\n", encoding="utf-8")
        raise SystemExit(0)

    p2p_root = ET.parse("/tmp/p2p.xml").getroot()
    p2p_cases = list(p2p_root.iter("testcase"))
    p2p_bad = sum(
        1
        for tc in p2p_cases
        if tc.find("failure") is not None
        or tc.find("error") is not None
        or tc.find("skipped") is not None
    )
    print(f"P2P_SUMMARY: total={len(p2p_cases)} bad={p2p_bad}")
    if not p2p_cases or p2p_bad > 0:
        reward_path.write_text("0.0\n", encoding="utf-8")
        raise SystemExit(0)

    f2p_root = ET.parse("/tmp/f2p.xml").getroot()
    f2p_cases = list(f2p_root.iter("testcase"))
    if not f2p_cases:
        reward_path.write_text("0.0\n", encoding="utf-8")
        raise SystemExit(0)

    f2p_passed = sum(
        1
        for tc in f2p_cases
        if tc.find("failure") is None
        and tc.find("error") is None
        and tc.find("skipped") is None
    )
    reward = f2p_passed / len(f2p_cases)
    print(f"F2P_SUMMARY: total={len(f2p_cases)} passed={f2p_passed} reward={reward}")
    reward_path.write_text(f"{reward:.6f}".rstrip("0").rstrip(".") + "\n" if reward not in (0.0, 1.0) else f"{reward:.1f}\n", encoding="utf-8")
except Exception as exc:
    print(f"Verifier internal error: {exc}")
    raise SystemExit(1)
PY
"""


def _source_context_for_candidate(candidate: dict[str, Any], click_dir: Path) -> str:
    files = list(candidate["files_likely_touched"])
    if "src/click/__init__.py" not in files:
        files.append("src/click/__init__.py")
    sections: list[str] = []
    for rel in files:
        content = (click_dir / rel).read_text(encoding="utf-8")
        sections.append(f"=== FILE: {rel} ===\n{content}")
    return "\n\n".join(sections)


def build_task(
    candidate: dict[str, Any],
    *,
    llm: LLMClient,
    cfg: dict[str, Any] | None = None,
    tasks_root: Path | None = None,
) -> Path:
    """Build a complete Harbor task folder for one selected feature candidate."""
    cfg = cfg or load_config()
    task_id = candidate["id"]
    task_dir = (tasks_root or PATHS.tasks_dir) / task_id
    if task_dir.exists():
        shutil.rmtree(task_dir)

    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "solution").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(parents=True, exist_ok=True)

    build_temp = float(cfg["llm"]["temperatures"].get("build", 0.2))

    # 1. Instruction specification
    sys_instr = (PATHS.prompts_dir / "build_instruction_v1.md").read_text(encoding="utf-8")
    usr_instr = f"Feature candidate specification:\n{json.dumps(candidate, indent=2, sort_keys=True)}"
    res_instr = llm.complete(
        stage="build_instruction",
        label=task_id,
        system_prompt=sys_instr,
        user_prompt=usr_instr,
        temperature=build_temp,
    )
    instruction_text = res_instr.text.strip() + "\n"
    (task_dir / "instruction.md").write_text(instruction_text, encoding="utf-8")

    # 2. Reference solution (full replacement files -> real git diff)
    sys_sol = (PATHS.prompts_dir / "build_solution_v1.md").read_text(encoding="utf-8")
    src_context = _source_context_for_candidate(candidate, PATHS.click_repo)
    usr_sol = (
        f"Specification (instruction.md):\n{instruction_text}\n\n"
        f"Candidate metadata:\n{json.dumps(candidate, indent=2, sort_keys=True)}\n\n"
        f"Target repository files at commit {cfg['repo']['base_commit']}:\n{src_context}"
    )
    res_sol = llm.complete(
        stage="build_solution",
        label=task_id,
        system_prompt=sys_sol,
        user_prompt=usr_sol,
        temperature=build_temp,
        json_mode=True,
    )
    modified_files = json.loads(strip_json_fences(res_sol.text))
    if not isinstance(modified_files, dict) or not modified_files:
        raise ValueError(f"Expected non-empty dict of modified files for {task_id}")
    patch_text = make_git_patch(
        PATHS.click_repo, cfg["repo"]["base_commit"], modified_files
    )
    (task_dir / "solution" / "solution.patch").write_text(patch_text, encoding="utf-8")
    solve_sh = task_dir / "solution" / "solve.sh"
    solve_sh.write_text(_render_solve_sh(), encoding="utf-8")
    solve_sh.chmod(0o755)

    # 3. Feature pytest suite
    sys_tests = (PATHS.prompts_dir / "build_tests_v1.md").read_text(encoding="utf-8")
    usr_tests = (
        f"Specification (instruction.md):\n{instruction_text}\n\n"
        f"Candidate metadata:\n{json.dumps(candidate, indent=2, sort_keys=True)}"
    )
    res_tests = llm.complete(
        stage="build_tests",
        label=task_id,
        system_prompt=sys_tests,
        user_prompt=usr_tests,
        temperature=build_temp,
    )
    test_source = _strip_code_fences(res_tests.text, "python")
    fail_to_pass = extract_test_ids(test_source)
    (task_dir / "tests" / "test_feature.py").write_text(test_source, encoding="utf-8")
    (task_dir / "tests" / "fail_to_pass.json").write_text(
        json.dumps(fail_to_pass, indent=2) + "\n", encoding="utf-8"
    )
    shutil.copyfile(PATHS.pass_to_pass_file, task_dir / "tests" / "pass_to_pass.json")
    test_sh = task_dir / "tests" / "test.sh"
    test_sh.write_text(_render_test_sh(), encoding="utf-8")
    test_sh.chmod(0o755)

    # 4. Task configuration & Dockerfile
    (task_dir / "task.toml").write_text(_render_task_toml(candidate, cfg), encoding="utf-8")
    (task_dir / "environment" / "Dockerfile").write_text(
        _render_dockerfile(
            cfg["pipeline"]["docker_base_image"], cfg["repo"]["base_commit"]
        ),
        encoding="utf-8",
    )

    return task_dir


def run_build(
    *, llm: LLMClient, selected_path: Path | None = None
) -> list[Path]:
    """Build Harbor task directories for all selected candidates."""
    cfg = load_config()
    sel_path = selected_path or (PATHS.out_dir / "selected.json")
    selected = json.loads(sel_path.read_text(encoding="utf-8"))
    PATHS.tasks_dir.mkdir(parents=True, exist_ok=True)
    built: list[Path] = []
    for cand in selected:
        built.append(build_task(cand, llm=llm, cfg=cfg))
    return built
