"""Stage 2: Propose 12 candidate click features via cached LLM call."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from factory.config import PATHS, load_config
from factory.llm import LLMClient

REQUIRED_KEYS = {
    "id",
    "title",
    "category",
    "user_story",
    "public_api_change",
    "behaviour_rules",
    "edge_cases",
    "files_likely_touched",
    "why_not_upstream",
}


def _strip_json_fences(text: str) -> str:
    stripped = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, flags=re.DOTALL)
    return match.group(1).strip() if match else stripped


def _build_repo_summary(repo_map: dict[str, Any]) -> str:
    compact = {
        "repo": repo_map["repo"],
        "tag": repo_map["tag"],
        "base_commit": repo_map["base_commit"],
        "exports": [e["symbol"] for e in repo_map["exports"]],
        "param_types": [
            {
                "class": p["class"],
                "type_name": p["type_name"],
                "init_params": [a["name"] for a in p["init_params"]],
            }
            for p in repo_map["param_types"]
        ],
        "core_signatures": {
            cls: [p["name"] for p in params]
            for cls, params in repo_map["core_signatures"].items()
        },
        "help_entry_points": repo_map["help_entry_points"],
        "modules": [
            {"path": m["path"], "lines": m["lines"]} for m in repo_map["modules"]
        ],
        "docs_index": repo_map["docs_index"],
    }
    return json.dumps(compact, indent=2, sort_keys=True)


def run_propose(
    *,
    llm: LLMClient,
    repo_map_path: Path | None = None,
    output_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Generate and validate 12 feature candidates from the analyzed repo map."""
    cfg = load_config()
    rm_path = repo_map_path or (PATHS.out_dir / "repo_map.json")
    repo_map = json.loads(rm_path.read_text(encoding="utf-8"))

    system_prompt = (PATHS.prompts_dir / "propose_v1.md").read_text(encoding="utf-8")
    propose_count = int(cfg["pipeline"].get("propose_count", 12))
    user_prompt = (
        f"Target repository summary:\n{_build_repo_summary(repo_map)}\n\n"
        f"Propose exactly {propose_count} feature candidates as a JSON array."
    )

    temp = float(cfg["llm"]["temperatures"].get("propose", 0.7))
    res = llm.complete(
        stage="propose",
        label="propose_12_candidates",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temp,
        json_mode=True,
    )

    raw_json = _strip_json_fences(res.text)
    candidates = json.loads(raw_json)
    if not isinstance(candidates, list) or len(candidates) < 5:
        raise ValueError(f"Expected list of >=5 candidates, got {type(candidates).__name__}")

    for idx, item in enumerate(candidates):
        if not isinstance(item, dict):
            raise ValueError(f"Candidate {idx} is not a JSON object")
        missing = REQUIRED_KEYS - set(item.keys())
        if missing:
            raise ValueError(f"Candidate {item.get('id', idx)} missing keys: {sorted(missing)}")

    out = output_path or (PATHS.out_dir / "candidates.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(candidates, indent=2) + "\n", encoding="utf-8")
    return candidates
