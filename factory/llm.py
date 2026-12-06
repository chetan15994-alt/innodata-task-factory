"""Provider-agnostic LLM client with deterministic prompt-hash caching for replay."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from factory.config import PATHS, detect_available_provider, load_config


class LLMError(RuntimeError):
    """Raised when an LLM call or replay lookup cannot be satisfied."""


@dataclass
class LLMResult:
    text: str
    prompt_hash: str
    stage: str
    label: str
    provider: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    cached: bool = False
    latency_sec: float = 0.0


@dataclass
class UsageLedger:
    entries: list[dict[str, Any]] = field(default_factory=list)

    def record(self, res: LLMResult) -> None:
        self.entries.append(
            {
                "stage": res.stage,
                "label": res.label,
                "prompt_hash": res.prompt_hash,
                "provider": res.provider,
                "model": res.model,
                "tokens_in": res.tokens_in,
                "tokens_out": res.tokens_out,
                "cached": res.cached,
                "latency_sec": round(res.latency_sec, 3),
            }
        )

    def summary(self) -> dict[str, Any]:
        return {
            "calls": len(self.entries),
            "cache_hits": sum(1 for e in self.entries if e["cached"]),
            "live_calls": sum(1 for e in self.entries if not e["cached"]),
            "tokens_in": sum(e["tokens_in"] for e in self.entries),
            "tokens_out": sum(e["tokens_out"] for e in self.entries),
            "providers": sorted({e["provider"] for e in self.entries}),
            "models": sorted({e["model"] for e in self.entries}),
            "entries": self.entries,
        }


def strip_json_fences(text: str) -> str:
    """Strip optional Markdown JSON code fences from model output."""
    stripped = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, flags=re.DOTALL)
    return match.group(1).strip() if match else stripped


def compute_prompt_hash(stage: str, label: str, system_prompt: str, user_prompt: str) -> str:
    """Compute canonical SHA-256 hash for deterministic cache lookup."""
    payload = json.dumps(
        {
            "stage": stage,
            "label": label,
            "system": system_prompt,
            "user": user_prompt,
        },
        sort_keys=True,
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def save_cache_entry(
    cache_dir: Path,
    *,
    stage: str,
    label: str,
    system_prompt: str,
    user_prompt: str,
    response_text: str,
    provider: str,
    model: str,
    tokens_in: int = 0,
    tokens_out: int = 0,
) -> Path:
    """Persist a deterministic prompt/response entry in cache/llm/."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = compute_prompt_hash(stage, label, system_prompt, user_prompt)
    path = cache_dir / f"{digest}.json"
    record = {
        "prompt_hash": digest,
        "stage": stage,
        "label": label,
        "provider": provider,
        "model": model,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "response": response_text,
    }
    path.write_text(json.dumps(record, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return path


class LLMClient:
    """Cached multi-provider LLM client supporting live API calls and offline replay."""

    def __init__(
        self,
        *,
        replay: bool = False,
        refresh_cache: bool = False,
        cache_dir: Path | None = None,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.config = config or load_config()
        llm_cfg = self.config.get("llm", {})
        self.replay = replay
        self.refresh_cache = refresh_cache
        self.cache_dir = cache_dir or (PATHS.root / llm_cfg.get("cache_dir", "cache/llm"))
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.configured_provider = llm_cfg.get("provider", "auto")
        self.default_model = llm_cfg.get("model", "gemini-2.5-flash")
        self.ledger = UsageLedger()

    def _resolve_provider(self) -> str:
        if self.configured_provider and self.configured_provider != "auto":
            return str(self.configured_provider)
        detected = detect_available_provider()
        if detected:
            return detected
        raise LLMError(
            "No API key found (GEMINI_API_KEY, ANTHROPIC_API_KEY, or OPENAI_API_KEY). "
            "Set a key in .env or run with --replay using cached outputs."
        )

    def complete(
        self,
        *,
        stage: str,
        label: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        json_mode: bool = False,
    ) -> LLMResult:
        """Return model response from cache or live provider API."""
        digest = compute_prompt_hash(stage, label, system_prompt, user_prompt)
        cache_path = self.cache_dir / f"{digest}.json"

        if cache_path.exists() and (self.replay or not self.refresh_cache):
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            res = LLMResult(
                text=data["response"],
                prompt_hash=digest,
                stage=stage,
                label=label,
                provider=data.get("provider", "cache"),
                model=data.get("model", "cached"),
                tokens_in=int(data.get("tokens_in", 0)),
                tokens_out=int(data.get("tokens_out", 0)),
                cached=True,
                latency_sec=0.0,
            )
            self.ledger.record(res)
            return res

        if self.replay:
            raise LLMError(
                f"Replay cache miss for stage={stage!r} label={label!r} (hash={digest[:12]}). "
                f"Expected file: {cache_path}"
            )

        provider = self._resolve_provider()
        t0 = time.monotonic()
        max_attempts = 3
        last_exc: Exception | None = None
        for attempt in range(max_attempts):
            try:
                if provider == "gemini":
                    text, model, tok_in, tok_out = self._call_gemini(
                        system_prompt, user_prompt, temperature=temperature, json_mode=json_mode
                    )
                elif provider == "anthropic":
                    text, model, tok_in, tok_out = self._call_anthropic(
                        system_prompt, user_prompt, temperature=temperature
                    )
                elif provider == "openai":
                    text, model, tok_in, tok_out = self._call_openai(
                        system_prompt, user_prompt, temperature=temperature, json_mode=json_mode
                    )
                else:
                    raise LLMError(f"Unsupported provider: {provider!r}")
                break
            except LLMError:
                raise
            except Exception as exc:
                last_exc = exc
                if attempt + 1 >= max_attempts:
                    raise LLMError(f"{provider} call failed after {max_attempts} attempts: {exc}") from exc
                time.sleep(2**attempt)
        dt = time.monotonic() - t0

        save_cache_entry(
            self.cache_dir,
            stage=stage,
            label=label,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_text=text,
            provider=provider,
            model=model,
            tokens_in=tok_in,
            tokens_out=tok_out,
        )
        res = LLMResult(
            text=text,
            prompt_hash=digest,
            stage=stage,
            label=label,
            provider=provider,
            model=model,
            tokens_in=tok_in,
            tokens_out=tok_out,
            cached=False,
            latency_sec=dt,
        )
        self.ledger.record(res)
        return res

    def _call_gemini(
        self, system_prompt: str, user_prompt: str, *, temperature: float, json_mode: bool
    ) -> tuple[str, str, int, int]:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        model = self.default_model
        cfg_kwargs: dict[str, Any] = {
            "system_instruction": system_prompt,
            "temperature": temperature,
        }
        if json_mode:
            cfg_kwargs["response_mime_type"] = "application/json"
        response = client.models.generate_content(
            model=model,
            contents=user_prompt,
            config=types.GenerateContentConfig(**cfg_kwargs),
        )
        usage = getattr(response, "usage_metadata", None)
        tok_in = int(getattr(usage, "prompt_token_count", 0) or 0)
        tok_out = int(getattr(usage, "candidates_token_count", 0) or 0)
        return response.text or "", model, tok_in, tok_out

    def _call_anthropic(
        self, system_prompt: str, user_prompt: str, *, temperature: float
    ) -> tuple[str, str, int, int]:
        import anthropic

        client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        model = self.config.get("llm", {}).get("anthropic_model", "claude-sonnet-4-20250514")
        msg = client.messages.create(
            model=model,
            max_tokens=8192,
            temperature=temperature,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        tok_in = int(getattr(msg.usage, "input_tokens", 0) or 0)
        tok_out = int(getattr(msg.usage, "output_tokens", 0) or 0)
        return text, model, tok_in, tok_out

    def _call_openai(
        self, system_prompt: str, user_prompt: str, *, temperature: float, json_mode: bool
    ) -> tuple[str, str, int, int]:
        import openai

        client = openai.OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        model = self.config.get("llm", {}).get("openai_model", "gpt-4o")
        kwargs: dict[str, Any] = {
            "model": model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        resp = client.chat.completions.create(**kwargs)
        text = resp.choices[0].message.content or ""
        tok_in = int(getattr(resp.usage, "prompt_tokens", 0) or 0)
        tok_out = int(getattr(resp.usage, "completion_tokens", 0) or 0)
        return text, model, tok_in, tok_out

    def write_usage_report(self, path: Path | None = None) -> Path:
        out_path = path or (PATHS.out_dir / "llm_usage.json")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(self.ledger.summary(), indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )
        return out_path
