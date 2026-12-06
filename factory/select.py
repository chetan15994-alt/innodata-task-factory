"""Stage 3: Upstream collision filtering and diversity selection of 5 candidates."""

from __future__ import annotations

import json
import keyword
import re
import subprocess
from pathlib import Path
from typing import Any

from factory.config import PATHS, load_config


def _extract_candidate_symbols(candidate: dict[str, Any]) -> list[str]:
    explicit = [
        sym.strip()
        for sym in candidate.get("api_symbols", [])
        if isinstance(sym, str) and sym.strip()
    ]
    if explicit:
        return list(dict.fromkeys(explicit))

    symbols: list[str] = []
    api_text = str(candidate.get("public_api_change", ""))
    for m in re.finditer(r"click\.([A-Za-z_][A-Za-z0-9_]*)", api_text):
        symbols.append(m.group(1))
    for m in re.finditer(r"([a-z_][a-z0-9_]*)\s*=", api_text):
        name = m.group(1)
        if name not in {"default", "min", "max", "separator", "on_duplicate", "cls", "name"}:
            symbols.append(name)

    return list(dict.fromkeys(symbols))


def _git_refs_to_check(click_dir: Path) -> list[str]:
    refs = ["HEAD"]
    res = subprocess.run(
        ["git", "-C", str(click_dir), "rev-parse", "--verify", "origin/main"],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0:
        refs.append("origin/main")
    return refs


def check_upstream_and_collisions(
    candidate: dict[str, Any], repo_map: dict[str, Any], click_dir: Path
) -> list[str]:
    """Return a list of rejection reasons, empty if the candidate is clean."""
    reasons: list[str] = []
    symbols = _extract_candidate_symbols(candidate)
    if not symbols:
        reasons.append("No public API symbols declared or extracted")
        return reasons

    exports = {e["symbol"] for e in repo_map["exports"]}
    core_params = {
        cls: {p["name"] for p in params}
        for cls, params in repo_map["core_signatures"].items()
    }
    api_text = str(candidate.get("public_api_change", ""))
    refs = _git_refs_to_check(click_dir)

    for sym in symbols:
        if not sym.isidentifier() or keyword.iskeyword(sym):
            reasons.append(f"Invalid or keyword symbol name: {sym!r}")
            continue

        if f"click.{sym}" in api_text and sym in exports:
            reasons.append(f"Symbol click.{sym} already exported at base_commit")

        for cls_name, existing_params in core_params.items():
            if cls_name in api_text and f"{sym}=" in api_text and sym in existing_params:
                reasons.append(
                    f"Parameter {sym!r} already exists on {cls_name}.__init__"
                )

        # Search click source and CHANGES.md at both base_commit and origin/main
        for ref in refs:
            if sym[0].isupper():
                pattern = rf"(class|def)[[:space:]]+{re.escape(sym)}([^A-Za-z0-9_]|$)"
            else:
                pattern = rf"(^|[[:space:]])def[[:space:]]+{re.escape(sym)}([^A-Za-z0-9_]|$)|(^|[^A-Za-z0-9_]){re.escape(sym)}[[:space:]]*:"
            cmd = [
                "git",
                "-C",
                str(click_dir),
                "grep",
                "-n",
                "-E",
                pattern,
                ref,
                "--",
                "src/click/",
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode == 0 and proc.stdout.strip():
                hits = [
                    ln
                    for ln in proc.stdout.strip().splitlines()
                    if ":param " not in ln
                ]
                if not hits:
                    continue
                first_hit = hits[0]
                if sym[0].isupper() or f"def {sym}" in first_hit or any(
                    cls_name in api_text
                    for cls_name in (*core_params.keys(), "CliRunner")
                ):
                    reasons.append(f"Upstream symbol collision at {ref}: {first_hit}")
                    break

    # Validate likely touched files exist in src/click
    touched = candidate.get("files_likely_touched", [])
    if not touched:
        reasons.append("No files_likely_touched specified")
    for rel in touched:
        if not (click_dir / rel).exists():
            reasons.append(f"Target file does not exist in click: {rel}")

    return reasons


def _primary_files(candidate: dict[str, Any]) -> set[str]:
    files = set(candidate.get("files_likely_touched", []))
    non_init = {f for f in files if not f.endswith("__init__.py")}
    return non_init or files


def _candidate_distance(a: dict[str, Any], b: dict[str, Any]) -> float:
    cat_dist = 0.0 if a["category"] == b["category"] else 1.0
    fa = _primary_files(a)
    fb = _primary_files(b)
    file_union = len(fa | fb) or 1
    file_dist = 1.0 - (len(fa & fb) / file_union)
    sa = set(_extract_candidate_symbols(a))
    sb = set(_extract_candidate_symbols(b))
    sym_union = len(sa | sb) or 1
    sym_dist = 1.0 - (len(sa & sb) / sym_union)
    return 0.5 * cat_dist + 0.35 * file_dist + 0.15 * sym_dist


def _select_diverse(pool: list[dict[str, Any]], count: int) -> tuple[list[dict[str, Any]], list[tuple[dict[str, Any], str]]]:
    """Greedy max-min selection enforcing category uniqueness and <=1 shared primary file."""
    selected: list[dict[str, Any]] = []
    remaining = list(pool)

    # Seed deterministically with highest priority / first clean candidate in pool
    if remaining:
        selected.append(remaining.pop(0))

    skipped_reasons: dict[str, str] = {}

    while len(selected) < count and remaining:
        best_idx = -1
        best_score = -1.0
        for idx, cand in enumerate(remaining):
            if any(cand["category"] == s["category"] for s in selected):
                skipped_reasons.setdefault(
                    cand["id"], f"Duplicate category {cand['category']!r}"
                )
                continue
            cand_files = _primary_files(cand)
            too_much_overlap = False
            for s in selected:
                shared = cand_files & _primary_files(s)
                if len(shared) > 1:
                    skipped_reasons.setdefault(
                        cand["id"],
                        f"Shares >1 primary file ({sorted(shared)}) with {s['id']}",
                    )
                    too_much_overlap = True
                    break
            if too_much_overlap:
                continue

            min_dist = min(_candidate_distance(cand, s) for s in selected)
            richness = min(
                1.0,
                (len(cand.get("behaviour_rules", [])) + len(cand.get("edge_cases", [])))
                / 10.0,
            )
            score = 0.60 * min_dist + 0.40 * richness
            if score > best_score:
                best_score = score
                best_idx = idx

        if best_idx == -1:
            break
        selected.append(remaining.pop(best_idx))

    unselected_with_reasons: list[tuple[dict[str, Any], str]] = []
    for cand in remaining:
        reason = skipped_reasons.get(
            cand["id"], "Lower diversity score / backup candidate after top 5 filled"
        )
        unselected_with_reasons.append((cand, reason))
    return selected, unselected_with_reasons


def run_select(
    *,
    candidates_path: Path | None = None,
    repo_map_path: Path | None = None,
) -> dict[str, Any]:
    """Filter candidates against upstream click and pick 5 diverse tasks."""
    cfg = load_config()
    select_count = int(cfg["pipeline"].get("select_count", 5))
    c_path = candidates_path or (PATHS.out_dir / "candidates.json")
    rm_path = repo_map_path or (PATHS.out_dir / "repo_map.json")

    candidates = json.loads(c_path.read_text(encoding="utf-8"))
    repo_map = json.loads(rm_path.read_text(encoding="utf-8"))

    PATHS.rejected_dir.mkdir(parents=True, exist_ok=True)
    for old_rej in PATHS.rejected_dir.glob("*.json"):
        if not old_rej.name.endswith("_stage5.json"):
            old_rej.unlink()
    clean_pool: list[dict[str, Any]] = []
    rejected_stage3: list[dict[str, Any]] = []

    for cand in candidates:
        reasons = check_upstream_and_collisions(cand, repo_map, PATHS.click_repo)
        if reasons:
            entry = {
                "id": cand["id"],
                "stage": "select",
                "title": cand["title"],
                "category": cand["category"],
                "reasons": reasons,
                "candidate": cand,
            }
            rejected_stage3.append(entry)
            (PATHS.rejected_dir / f"{cand['id']}.json").write_text(
                json.dumps(entry, indent=2) + "\n", encoding="utf-8"
            )
        else:
            clean_pool.append(cand)

    selected, backups = _select_diverse(clean_pool, select_count)
    if len(selected) < select_count:
        raise RuntimeError(
            f"Only {len(selected)} diverse candidates survived selection (need {select_count})."
        )

    backup_list = [
        {"candidate": cand, "not_selected_reason": reason} for cand, reason in backups
    ]

    (PATHS.out_dir / "selected.json").write_text(
        json.dumps(selected, indent=2) + "\n", encoding="utf-8"
    )
    (PATHS.out_dir / "backups.json").write_text(
        json.dumps(backup_list, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# Feature selection summary",
        "",
        f"Proposed: {len(candidates)} | Passed upstream/collision checks: {len(clean_pool)} | Rejected at upstream check: {len(rejected_stage3)} | Selected: {len(selected)}",
        "",
        "## Selected tasks (5)",
        "",
        "| # | Task ID | Category | Primary files | Public API |",
        "|---|---|---|---|---|",
    ]
    for i, c in enumerate(selected, 1):
        files = ", ".join(sorted(_primary_files(c)))
        lines.append(
            f"| {i} | `{c['id']}` | `{c['category']}` | `{files}` | `{c['public_api_change']}` |"
        )

    lines.extend(["", "## Rejected at upstream / collision check", ""])
    if rejected_stage3:
        lines.extend(["| Task ID | Category | Reason |", "|---|---|---|"])
        for r in rejected_stage3:
            lines.append(
                f"| `{r['id']}` | `{r['category']}` | {'; '.join(r['reasons'])} |"
            )
    else:
        lines.append("None.")

    lines.extend(["", "## Surviving backups not selected in top 5", ""])
    if backups:
        lines.extend(["| Task ID | Category | Reason not selected |", "|---|---|---|"])
        for c, reason in backups:
            lines.append(f"| `{c['id']}` | `{c['category']}` | {reason} |")
    else:
        lines.append("None.")

    (PATHS.out_dir / "selection.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "proposed": len(candidates),
        "rejected": rejected_stage3,
        "selected": selected,
        "backups": backup_list,
    }
