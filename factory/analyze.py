"""Stage 1: Static AST analysis of pallets/click source, tests, and docs."""

from __future__ import annotations

import ast
import json
import subprocess
from pathlib import Path
from typing import Any

from factory.config import PATHS, load_config


def _format_arg_default(node: ast.expr | None) -> str | None:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return "..."


def _extract_params(args: ast.arguments) -> list[dict[str, Any]]:
    params: list[dict[str, Any]] = []
    pos_args = list(args.posonlyargs) + list(args.args)
    pos_defaults: list[ast.expr | None] = [None] * (len(pos_args) - len(args.defaults)) + list(
        args.defaults
    )
    for arg, default in zip(pos_args, pos_defaults):
        if arg.arg in ("self", "cls"):
            continue
        params.append(
            {
                "name": arg.arg,
                "kind": "positional_or_keyword",
                "default": _format_arg_default(default),
            }
        )
    if args.vararg:
        params.append({"name": f"*{args.vararg.arg}", "kind": "vararg", "default": None})
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        params.append(
            {
                "name": arg.arg,
                "kind": "keyword_only",
                "default": _format_arg_default(default),
            }
        )
    if args.kwarg:
        params.append({"name": f"**{args.kwarg.arg}", "kind": "kwarg", "default": None})
    return params


def _extract_class_str_attr(node: ast.ClassDef, attr_name: str) -> str | None:
    for stmt in node.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id == attr_name:
                    if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                        return stmt.value.value
        elif isinstance(stmt, ast.AnnAssign):
            if isinstance(stmt.target, ast.Name) and stmt.target.id == attr_name and stmt.value:
                if isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                    return stmt.value.value
    return None


def _analyze_module(path: Path, rel_path: str) -> dict[str, Any]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=rel_path)

    classes: list[dict[str, Any]] = []
    functions: list[dict[str, Any]] = []
    param_types: list[dict[str, Any]] = []
    help_entry_points: list[str] = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = [ast.unparse(b) for b in node.bases]
            methods: list[str] = []
            init_params: list[dict[str, Any]] = []
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods.append(item.name)
                    if item.name == "__init__":
                        init_params = _extract_params(item.args)
                    if "help" in item.name.lower() or "format" in item.name.lower():
                        help_entry_points.append(f"{node.name}.{item.name}")
            cls_info = {
                "name": node.name,
                "bases": bases,
                "lineno": node.lineno,
                "init_params": init_params,
                "public_methods": [m for m in methods if not m.startswith("_") or m == "__init__"],
            }
            classes.append(cls_info)
            if (
                not node.name.endswith("InfoDict")
                and (any("ParamType" in b for b in bases) or node.name.endswith("ParamType"))
            ):
                param_types.append(
                    {
                        "class": node.name,
                        "type_name": _extract_class_str_attr(node, "name"),
                        "bases": bases,
                        "init_params": init_params,
                        "methods": [m for m in methods if not m.startswith("_")],
                    }
                )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_"):
                functions.append(
                    {
                        "name": node.name,
                        "lineno": node.lineno,
                        "params": _extract_params(node.args),
                    }
                )
                if "help" in node.name.lower() or "format" in node.name.lower():
                    help_entry_points.append(node.name)

    return {
        "path": rel_path,
        "lines": len(source.splitlines()),
        "classes": classes,
        "functions": functions,
        "param_types": param_types,
        "help_entry_points": help_entry_points,
    }


def _extract_exports(init_path: Path) -> list[dict[str, str]]:
    tree = ast.parse(init_path.read_text(encoding="utf-8"), filename="__init__.py")
    exports: list[dict[str, str]] = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                exports.append(
                    {
                        "symbol": alias.asname or alias.name,
                        "source_module": node.module,
                    }
                )
    return exports


def _map_tests(tests_dir: Path, known_exports: set[str], module_stems: set[str]) -> dict[str, Any]:
    test_files: list[dict[str, Any]] = []
    module_to_tests: dict[str, list[str]] = {stem: [] for stem in sorted(module_stems)}
    help_fixtures: list[str] = []

    for path in sorted(tests_dir.rglob("*.py")):
        rel = path.relative_to(tests_dir.parent).as_posix()
        text = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError:
            continue

        test_funcs: list[str] = []
        imported_modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                test_funcs.append(node.name)
            elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("click."):
                imported_modules.add(node.module.split(".")[1])
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                if node.value.id == "click" and node.attr in module_stems:
                    imported_modules.add(node.attr)

        for stem in sorted(module_stems):
            if stem in imported_modules or stem in path.stem:
                module_to_tests[stem].append(rel)

        if "--help" in text or "get_help" in text:
            help_fixtures.append(rel)

        test_files.append(
            {
                "path": rel,
                "test_functions": len(test_funcs),
                "has_cli_runner": "CliRunner" in text or "runner" in text,
                "has_help_checks": "--help" in text or "get_help" in text,
            }
        )

    return {
        "test_files": test_files,
        "module_to_tests": {k: v for k, v in module_to_tests.items() if v},
        "help_fixture_files": help_fixtures,
    }


def _index_docs(docs_dir: Path) -> list[dict[str, Any]]:
    index: list[dict[str, Any]] = []
    if not docs_dir.exists():
        return index
    for path in sorted(docs_dir.glob("*.md")):
        headings: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith(("# ", "## ")):
                headings.append(line.lstrip("# ").strip())
        index.append({"file": path.name, "headings": headings[:12]})
    return index


def verify_click_checkout(click_dir: Path, base_commit: str) -> str:
    """Verify the target click repository is checked out at the pinned commit."""
    if not click_dir.exists():
        raise FileNotFoundError(f"Missing click checkout at {click_dir}")
    head = subprocess.check_output(
        ["git", "-C", str(click_dir), "rev-parse", "HEAD"], text=True
    ).strip()
    if head != base_commit:
        raise RuntimeError(
            f"work/click HEAD is {head}, expected base_commit {base_commit}"
        )
    return head


def run_analyze(output_path: Path | None = None) -> dict[str, Any]:
    """Analyze pallets/click at base_commit and emit out/repo_map.json."""
    cfg = load_config()
    repo_cfg = cfg["repo"]
    click_dir = PATHS.click_repo
    head = verify_click_checkout(click_dir, repo_cfg["base_commit"])

    src_dir = click_dir / "src" / "click"
    exports = _extract_exports(src_dir / "__init__.py")
    export_names = {e["symbol"] for e in exports}

    modules: list[dict[str, Any]] = []
    param_types: list[dict[str, Any]] = []
    core_signatures: dict[str, list[dict[str, Any]]] = {}
    help_entry_points: list[str] = []
    module_stems: set[str] = set()

    for py_path in sorted(src_dir.glob("*.py")):
        rel = py_path.relative_to(click_dir).as_posix()
        mod = _analyze_module(py_path, rel)
        modules.append(mod)
        module_stems.add(py_path.stem)
        param_types.extend(mod["param_types"])
        for hp in mod["help_entry_points"]:
            help_entry_points.append(f"{rel}:{hp}")
        for cls in mod["classes"]:
            if cls["name"] in {"Parameter", "Option", "Argument", "Command", "Group", "Context"}:
                core_signatures[cls["name"]] = cls["init_params"]

    test_map = _map_tests(click_dir / "tests", export_names, module_stems)
    docs_index = _index_docs(click_dir / "docs")

    repo_map: dict[str, Any] = {
        "repo": repo_cfg["name"],
        "tag": repo_cfg["tag"],
        "base_commit": head,
        "license": repo_cfg["license"],
        "exports": exports,
        "core_signatures": core_signatures,
        "param_types": param_types,
        "help_entry_points": help_entry_points,
        "modules": modules,
        "tests": test_map,
        "docs_index": docs_index,
    }

    target = output_path or (PATHS.out_dir / "repo_map.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(repo_map, indent=2) + "\n", encoding="utf-8")
    return repo_map
