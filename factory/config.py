"""Configuration and path helpers for the task factory."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "config" / "factory.yaml"


@dataclass(frozen=True)
class FactoryPaths:
    root: Path = ROOT_DIR
    config: Path = CONFIG_PATH
    click_repo: Path = ROOT_DIR / "work" / "click"
    cache_llm: Path = ROOT_DIR / "cache" / "llm"
    tasks_dir: Path = ROOT_DIR / "tasks"
    out_dir: Path = ROOT_DIR / "out"
    rejected_dir: Path = ROOT_DIR / "out" / "rejected"
    logs_dir: Path = ROOT_DIR / "out" / "logs"
    runs_dir: Path = ROOT_DIR / "out" / "runs"
    prompts_dir: Path = ROOT_DIR / "factory" / "prompts"
    pass_to_pass_file: Path = ROOT_DIR / "config" / "pass_to_pass.json"


PATHS = FactoryPaths()


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load factory configuration YAML and optional .env credentials."""
    env_file = ROOT_DIR / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=False)
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in {path}")
    return data


def detect_available_provider() -> str | None:
    """Return the first configured LLM provider based on environment keys."""
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return None
