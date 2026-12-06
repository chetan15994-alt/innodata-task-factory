"""Stage 5 repair loop: feed failing validation logs back to the LLM."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from factory.build import extract_test_ids, make_git_patch
from factory.config import PATHS, load_config
from factory.llm import LLMClient


def _strip_json_fences(text: str) -> str:
    stripped = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, flags=re.DOTALL)
    return match.group(1).strip() if match else stripped


def attempt_repair(
    task_dir: Path,
    *,
    gate: str,
    failure_log: str,
    round_num: int,
    llm: LLMClient,
) -> dict[str, Any]:
    """Request a repair from the model and update task artifacts in place."""
    cfg = load_config()
    task_id = task_dir.name
    sys_prompt = (PATHS.prompts_dir / "repair_v1.md").read_text(encoding="utf-8")

    instruction = (task_dir / "instruction.md").read_text(encoding="utf-8")
    patch = (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8")
    tests = (task_dir / "tests" / "test_feature.py").read_text(encoding="utf-8")

    user_prompt = (
        f"Task ID: {task_id}\n"
        f"Failed gate: {gate}\n"
        f"Repair round: {round_num}\n\n"
        f"Failure log:\n{failure_log[-8000:]}\n\n"
        f"Current instruction.md:\n{instruction}\n\n"
        f"Current solution.patch:\n{patch}\n\n"
        f"Current tests/test_feature.py:\n{tests}"
    )

    temp = float(cfg["llm"]["temperatures"].get("repair", 0.1))
    res = llm.complete(
        stage="repair",
        label=f"{task_id}_round_{round_num}_{gate}",
        system_prompt=sys_prompt,
        user_prompt=user_prompt,
        temperature=temp,
        json_mode=True,
    )
    payload = json.loads(_strip_json_fences(res.text))

    if payload.get("instruction"):
        (task_dir / "instruction.md").write_text(
            payload["instruction"].strip() + "\n", encoding="utf-8"
        )
    if payload.get("files"):
        new_patch = make_git_patch(
            PATHS.click_repo, cfg["repo"]["base_commit"], payload["files"]
        )
        (task_dir / "solution" / "solution.patch").write_text(new_patch, encoding="utf-8")
    if payload.get("test_feature"):
        test_src = payload["test_feature"].strip() + "\n"
        f2p = extract_test_ids(test_src)
        (task_dir / "tests" / "test_feature.py").write_text(test_src, encoding="utf-8")
        (task_dir / "tests" / "fail_to_pass.json").write_text(
            json.dumps(f2p, indent=2) + "\n", encoding="utf-8"
        )

    log_dir = PATHS.logs_dir / task_dir.name
    log_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "task_id": task_id,
        "round": round_num,
        "gate": gate,
        "diagnosis": payload.get("diagnosis", ""),
        "updated_keys": [k for k in ("instruction", "files", "test_feature") if payload.get(k)],
    }
    (log_dir / f"repair_round_{round_num}.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8"
    )
    return record
