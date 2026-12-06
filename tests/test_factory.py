"""Comprehensive unit, contract, and integrity tests for innodata-task-factory."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

from factory.analyze import _extract_params
from factory.build import _validate_rel_path, extract_test_ids
from factory.config import PATHS, load_config
from factory.llm import LLMClient, LLMError, compute_prompt_hash, save_cache_entry, strip_json_fences
from factory.mutate import generate_mutants_for_file, parse_added_lines
from factory.select import _primary_files, _select_diverse
from factory.validate import check_instruction_leak

ROOT = PATHS.root
BANNED_RE = re.compile(
    r"\b(leverage|seamless|robust|delve|cutting-edge|empower|revolutioni|game-changer|comprehensive solution|harness|in today's world)\w*",
    re.I,
)


def test_strip_json_fences_variants() -> None:
    assert strip_json_fences('{"a": 1}') == '{"a": 1}'
    assert strip_json_fences('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert strip_json_fences('```\n[1, 2, 3]\n```') == '[1, 2, 3]'


def test_prompt_hash_and_replay_cache(tmp_path: Path) -> None:
    h1 = compute_prompt_hash("propose", "lbl", "sys", "usr")
    h2 = compute_prompt_hash("propose", "lbl", "sys", "usr")
    h3 = compute_prompt_hash("propose", "lbl", "sys", "usr2")
    assert h1 == h2 and h1 != h3 and len(h1) == 64

    save_cache_entry(
        tmp_path,
        stage="propose",
        label="lbl",
        system_prompt="sys",
        user_prompt="usr",
        response_text='{"ok": true}',
        provider="agent_fallback",
        model="test-model",
    )
    client = LLMClient(replay=True, cache_dir=tmp_path)
    hit = client.complete(stage="propose", label="lbl", system_prompt="sys", user_prompt="usr")
    assert hit.cached is True
    assert hit.text == '{"ok": true}'

    with pytest.raises(LLMError):
        client.complete(stage="propose", label="lbl", system_prompt="sys", user_prompt="miss")


@pytest.mark.parametrize(
    "bad_path",
    ["", "/etc/passwd", "../secret.py", "src/../../x.py", ".git/config"],
)
def test_validate_rel_path_rejects_unsafe_paths(bad_path: str) -> None:
    with pytest.raises(ValueError):
        _validate_rel_path(bad_path)


def test_validate_rel_path_accepts_normal_paths() -> None:
    assert _validate_rel_path("src/click/types.py") == Path("src/click/types.py")


def test_extract_test_ids_and_empty_rejection() -> None:
    src = "def helper():\n    pass\n\ndef test_alpha():\n    assert True\n\ndef test_beta():\n    assert True\n"
    assert extract_test_ids(src) == [
        "tests/test_feature.py::test_alpha",
        "tests/test_feature.py::test_beta",
    ]
    with pytest.raises(ValueError):
        extract_test_ids("def helper():\n    return 1\n")


def test_analyze_extract_params_kinds() -> None:
    tree = ast.parse("def f(self, a, b=1, *args, kw, kw2='x', **kwargs): pass")
    params = _extract_params(tree.body[0].args)  # type: ignore[arg-type]
    assert [p["name"] for p in params] == ["a", "b", "*args", "kw", "kw2", "**kwargs"]
    assert params[1]["default"] == "1"


def test_select_diverse_enforces_category_and_file_constraints() -> None:
    pool = [
        {
            "id": f"c{i}",
            "category": cat,
            "files_likely_touched": files,
            "api_symbols": [f"sym{i}"],
            "behaviour_rules": ["r1", "r2", "r3"],
            "edge_cases": ["e1", "e2"],
        }
        for i, (cat, files) in enumerate(
            [
                ("param-type", ["src/click/types.py"]),
                ("param-type", ["src/click/types.py"]),
                ("help-rendering", ["src/click/formatting.py", "src/click/core.py"]),
                ("command-dispatch", ["src/click/core.py", "src/click/shell_completion.py"]),
                ("value-aggregation", ["src/click/core.py", "src/click/types.py"]),
                ("constraints", ["src/click/core.py", "src/click/decorators.py"]),
            ]
        )
    ]
    selected, backups = _select_diverse(pool, 5)
    assert len(selected) == 5
    assert len({c["category"] for c in selected}) == 5
    for i, a in enumerate(selected):
        for b in selected[i + 1 :]:
            assert len(_primary_files(a) & _primary_files(b)) <= 1
    assert len(backups) == 1


def test_mutation_generation_scopes_to_added_lines_and_parses() -> None:
    diff = (
        "--- a/mod.py\n+++ b/mod.py\n"
        "@@ -1,2 +1,5 @@\n"
        " def keep(x):\n"
        "+    if x > 0 and x < 10:\n"
        "+        raise ValueError('bad')\n"
        "+    return x\n"
        "     return x == 0\n"
    )
    added = parse_added_lines(diff)
    assert added == {"mod.py": {2, 3, 4}}
    src = (
        "def keep(x):\n"
        "    if x > 0 and x < 10:\n"
        "        raise ValueError('bad')\n"
        "    return x\n"
    )
    mutants = generate_mutants_for_file("mod.py", src, added["mod.py"])
    assert len(mutants) >= 4
    for m in mutants:
        assert m.line in {2, 3, 4}
        ast.parse(m.mutated_source)


def test_instruction_leak_detector_catches_real_leaks(tmp_path: Path) -> None:
    td = tmp_path / "sample-task"
    (td / "solution").mkdir(parents=True)
    (td / "tests").mkdir(parents=True)
    (td / "tests" / "test_feature.py").write_text("def test_secret_case():\n    assert True\n", encoding="utf-8")
    (td / "solution" / "solution.patch").write_text(
        "--- a/src/click/core.py\n+++ b/src/click/core.py\n@@ -1,1 +1,2 @@\n+        return self._internal_secret_resolver(ctx)\n",
        encoding="utf-8",
    )
    (td / "instruction.md").write_text("Implement the feature cleanly.\n", encoding="utf-8")
    clean = check_instruction_leak(td)
    assert clean["passed"] is True

    (td / "instruction.md").write_text(
        "Must pass test_secret_case using `return self._internal_secret_resolver(ctx)`.\n",
        encoding="utf-8",
    )
    leaked = check_instruction_leak(td)
    assert leaked["passed"] is False
    assert leaked["leaked_test_names"] == ["test_secret_case"]
    assert leaked["leaked_body_lines"]


def test_shipped_packages_and_report_consistency() -> None:
    cfg = load_config()
    expected_commit = cfg["repo"]["base_commit"]
    assert len(expected_commit) == 40

    report = json.loads((ROOT / "out" / "report.json").read_text(encoding="utf-8"))
    assert report["summary"]["total_tasks"] == 5
    assert report["summary"]["tasks_passed"] == 5
    assert report["summary"]["cross_task_passed"] is True
    assert report["summary"]["overall_mutation_kill_rate"] >= 0.80

    task_ids = [t["task_id"] for t in report["tasks"]]
    assert len(task_ids) == 5

    for t in report["tasks"]:
        tid = t["task_id"]
        td = ROOT / "tasks" / tid
        assert (td / "instruction.md").exists()
        assert (td / "environment" / "Dockerfile").exists()
        assert (td / "solution" / "solution.patch").exists()
        assert (td / "solution" / "solve.sh").exists()
        assert (td / "tests" / "test_feature.py").exists()
        assert (td / "tests" / "test.sh").exists()
        assert expected_commit in (td / "task.toml").read_text(encoding="utf-8")
        assert len(json.loads((td / "tests" / "pass_to_pass.json").read_text(encoding="utf-8"))) == 2434
        assert check_instruction_leak(td)["passed"] is True
        assert t["nop_reward"] == 0.0
        assert t["oracle_flakiness_rewards"] == [1.0, 1.0, 1.0]
        assert t["mutation_kill_rate"] >= 0.80

    grid = report["variation"]["cross_task_grid"]
    for row_id, cols in grid.items():
        for col_id, score in cols.items():
            if row_id == col_id:
                assert score == 1.0
            else:
                assert score < 1.0


def test_no_banned_words_or_todos_in_shipped_docs_and_specs() -> None:
    targets = [
        ROOT / "README.md",
        ROOT / "docs" / "TECHNICAL.md",
        ROOT / "docs" / "VALIDATION.md",
        ROOT / "docs" / "HARBOR_NOTES.md",
        ROOT / "video" / "script.md",
        ROOT / "deck" / "deck.html",
        *sorted((ROOT / "tasks").glob("*/instruction.md")),
    ]
    for path in targets:
        text = path.read_text(encoding="utf-8")
        assert not BANNED_RE.search(text), f"Banned word in {path}"
        assert "TODO" not in text and "FIXME" not in text, f"TODO/FIXME in {path}"


def test_all_factory_modules_import_and_cli_help() -> None:
    import importlib

    for mod in (
        "factory.__main__",
        "factory.analyze",
        "factory.build",
        "factory.config",
        "factory.llm",
        "factory.mutate",
        "factory.propose",
        "factory.repair",
        "factory.report",
        "factory.select",
        "factory.validate",
        "factory.variation",
    ):
        importlib.import_module(mod)

    from factory.__main__ import main

    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
