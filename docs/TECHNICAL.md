# Technical design and architecture

## Overview and design decisions

`innodata-task-factory` builds Harbor 0.25 coding evaluation tasks automatically from `pallets/click` tag `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`). Rather than generating ad-hoc repositories or hand-patching benchmark tasks, the pipeline separates generation from verification through six stages (`analyze -> propose -> select -> build -> validate -> report`) and treats every generated task as untrusted until it clears seven automated gates (`G1` through `G7`).

Key architectural choices:

1. **Whole-file generation with clean `git diff` extraction (`factory/build.py`)**: Models frequently miscount hunk offsets when asked to emit raw unified diffs. Instead, Stage 4 prompts for complete replacement files, applies them inside a detached `git worktree` of `work/click` at `base_commit`, and computes `solution/solution.patch` directly with `git diff --no-color`.
2. **AST repo map instead of raw repository dumps (`factory/analyze.py`)**: Stage 1 walks `src/click/*.py` via Python's `ast` module and extracts 65 public exports from `click/__init__.py`, 18 `ParamType` subclasses, core constructor parameter lists (`Context`, `Command`, `Group`, `Parameter`, `Option`, `Argument`), help-formatting entry points, test mappings, and `docs/*.md` headings into `out/repo_map.json`. Keeping the model input compact avoids context overflow and preserves deterministic prompt hashes.
3. **Full baseline `pass_to_pass` capture inside Docker (`config/pass_to_pass.json`)**: Inside `python:3.12-slim`, 24 tests in `tests/test_utils/test_echo_via_pager.py` originally failed because the slim Debian image lacked the `less` binary. Adding `less` to `environment/Dockerfile` brought the container baseline to 2,434 passing tests across two consecutive runs (24 platform-skipped tests and 1 expected xfail excluded). All 2,434 passing test IDs are stored in `tests/pass_to_pass.json` and executed via Python `subprocess.run` to preserve whitespace and bracket characters in parametrized node IDs.
4. **Harbor `shared` verifier mode (`docs/HARBOR_NOTES.md`)**: Inspecting `harbor==0.25.0` source showed that `VerifierEnvironmentMode.SEPARATE` launches a fresh container without `/app` workspace edits unless explicitly exported as artifacts. Because coding agents edit `/app` in place, tasks set `environment_mode = "shared"` and document `[metadata.harbor.lint] ignore = ["shared-verifier"]`.
5. **Deterministic prompt-hash cache (`factory/llm.py`)**: Every call hashes `(stage, label, system_prompt, user_prompt)` with SHA-256 and stores JSON records in `cache/llm/`. `make replay` executes the full pipeline with zero network calls or API keys and produces byte-identical `tasks/` directories.
6. **Subprocess timeout in AST mutation testing (`factory/mutate.py`)**: An initial mutation run on `click-command-aliases` produced a branch-deletion mutant (`M21` in `shell_completion.py`) that caused an infinite `while args:` loop in `pytest`. Adding a 5-second `subprocess.run(..., timeout=5)` guard kills infinite-loop mutants cleanly while keeping total mutation runtime around 5-8 seconds per task.

## Assumptions and reused components

- Reuses `harbor==0.25.0` (`OracleAgent`, `NopAgent`, `Verifier`, `harbor lint`, `harbor run`), `pytest==9.2.0` with `--junitxml` parsing, `pallets/click`'s own `pyproject.toml` (`filterwarnings = ["error"]`) and test suite, and Docker BuildKit layer caching across identical task base images.
- Assumes Docker Desktop or a Linux Docker daemon is available with `/var/run/docker.sock` mounted when running inside `docker compose run --rm factory make validate`. Note that `docker-compose.yml` mirrors `${PWD}:${PWD}` inside the container so bind-mounted paths passed through the host Docker socket resolve identically on host and container.

## Variation strategy

Stage 3 (`factory/select.py`) filters the 12 proposed candidates in two passes:

1. **Automated upstream collision check**: Runs `git grep` across `src/click/` at both `HEAD` (`8.5.1`) and `origin/main`, plus checks `repo_map.json` exports and core constructor parameters. Three candidates were rejected automatically: `click-custom-version-option` (already in `8.5.1`), `click-choice-aliases` (`Choice` class collision), and `click-parameter-spec` (`Parameter.spec` landed post-`8.5.1` on `origin/main`).
2. **Richness-weighted max-min diversity selection**: Greedily picks 5 tasks maximizing `0.60 * min_pairwise_distance + 0.40 * spec_richness` subject to at most one task per category and at most one shared non-`__init__` source file per task pair.

## Prompt-tuning and selector history

During pipeline development, three real prompt/selector issues were surfaced and fixed:

1. **POSIX `git grep` boundaries on macOS**: Early Stage 3 runs missed `origin/main` parameter collisions because macOS BSD `git grep -E` does not support `\b` or `\s`. Switching to `[[:space:]]` and explicit identifier bounds plus filtering `:param ` docstring lines resolved false negatives cleanly.
2. **Symbol extraction over-matching**: Scraping existing class names like `Option` from `click.Option(..., help_section=...)` caused valid option-extension candidates to look like duplicates. Restricting extraction to the explicit `api_symbols` array returned by `propose_v1.md` eliminated false rejections.
3. **Pure file-distance bias toward trivial stubs**: Pure Jaccard distance initially ranked a 2-rule `CliRunner` helper (`testing.py`) ahead of `click-key-value-param-type` (`types.py`, `core.py`) simply because `testing.py` had zero overlap with other candidates. Weighting specification richness (`40%`) alongside structural diversity (`60%`) restored the five-category balance while preserving the `<= 1` shared primary file constraint.

## Models, tools, and run cost

| Component | Configuration / Role | Cost / Usage |
|---|---|---|
| `factory/llm.py` (`google-genai`, `anthropic`, `openai`) | Live API client (`gemini-2.5-flash`, temp 0.7 / 0.2 / 0.1) | Configured in `config/factory.yaml`; USD 0.00 during cached replay |
| Antigravity (`antigravity-coding-agent`) | Authored pipeline code + Stage 2/4 `cache/llm/` entries (no `.env` API key set) | 16 cached calls (1 propose, 5 instructions, 5 solutions, 5 tests) |
| Harbor `0.25.0` + Docker | `nop` (`k=1`), `oracle` (`k=1`, `k=3`), mutation & cross-task containers | 188.97 s total validation wall time across all 5 tasks |
