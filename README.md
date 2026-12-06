# Innodata Task Factory

A self-checking benchmark task factory that generates Harbor 0.25 feature-development tasks from `pallets/click` at release `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`). Five of five selected tasks pass the full validation suite (`nop` reward `0.0`, `oracle` reward `1.0` across three runs, 2,434 baseline regression tests passing), achieving an overall AST mutation kill rate of 95.6% (108 of 113 mutants killed) and 0.00 cross-task off-diagonal pass rate.

## Quick start for judges

Validate all five shipped tasks inside Docker with no API key required:

```bash
docker compose run --rm factory make validate
```

Or rebuild every task deterministically from `cache/llm/` locally (`Python 3.10+`, Docker engine running):

```bash
make setup && make replay
```

## Validation results

All figures below are emitted from [out/report.json](out/report.json) and raw Harbor logs under `out/logs/`.

| Task ID | Category | Changed lines | Feature tests | Nop | Oracle (x3) | Mutation kill rate | Cross-task |
|---|---|---:|---:|---:|---|---:|---|
| `click-duration-param-type` | `param-type` | +131 / -0 | 8 | 0.0 | 1.0 / 1.0 / 1.0 | 92.0% (23/25) | PASS |
| `click-mutually-exclusive-options` | `parameter-constraints` | +94 / -0 | 7 | 0.0 | 1.0 / 1.0 / 1.0 | 96.0% (24/25) | PASS |
| `click-option-help-sections` | `help-rendering` | +24 / -5 | 8 | 0.0 | 1.0 / 1.0 / 1.0 | 100.0% (13/13) | PASS |
| `click-command-aliases` | `command-dispatch` | +94 / -6 | 8 | 0.0 | 1.0 / 1.0 / 1.0 | 96.0% (24/25) | PASS |
| `click-key-value-param-type` | `value-aggregation` | +121 / -2 | 10 | 0.0 | 1.0 / 1.0 / 1.0 | 96.0% (24/25) | PASS |

## Pipeline architecture

```mermaid
flowchart LR
    A[Analyze AST] --> B[Propose 12]
    B --> C[Select 5 + Upstream Check]
    C --> D[Build Packages]
    D --> E[Validate G1-G7]
    E -->|Fail <= 2 rounds| R[Repair Loop]
    R --> D
    E -->|Pass| F[Report & Package]
    E -->|Fail > 2 rounds| X[Reject & Promote Backup]
```

## Shipped tasks

- [`click-duration-param-type`](tasks/click-duration-param-type/instruction.md): `click.Duration(min=None, max=None)` parsing duration strings and plain seconds into `datetime.timedelta`.
- [`click-mutually-exclusive-options`](tasks/click-mutually-exclusive-options/instruction.md): `Option(..., exclusive_with=...)` symmetric CLI/envvar conflict detection and help metadata.
- [`click-option-help-sections`](tasks/click-option-help-sections/instruction.md): `Option(..., help_section=...)` and `HelpFormatter.write_option_sections` grouping options by first appearance.
- [`click-command-aliases`](tasks/click-command-aliases/instruction.md): `aliases` on `Command` and `Group.add_command` with nested resolution, help display, and primary-only completion.
- [`click-key-value-param-type`](tasks/click-key-value-param-type/instruction.md): `click.KeyValue(separator="=", on_duplicate=...)` parsing and `multiple=True` dictionary aggregation.

## Repository layout

```text
├── Makefile                 # setup, analyze, propose, select, build, validate, replay, report
├── Dockerfile               # Judge-runnable factory image with Harbor 0.25.0 and Docker CLI
├── docker-compose.yml       # Mounts /var/run/docker.sock for nested Harbor trials
├── config/                  # factory.yaml pin settings and 2,434 verified pass_to_pass IDs
├── factory/                 # Stage modules (analyze, propose, select, build, validate, mutate, variation, repair, report)
├── cache/llm/               # SHA-256 prompt-hashed responses enabling offline make replay
├── tasks/                   # Five self-contained Harbor 0.25 task packages
├── out/                     # report.json, report.md, variation_matrix.md, rejected/, logs/
├── tests/                   # Offline unit, security, schema, and contract tests (make test)
├── docs/                    # TECHNICAL.md, VALIDATION.md, HARBOR_NOTES.md, diagrams/
├── deck/                    # 10-slide PDF submission deck (<= 5 MB)
└── video/                   # Demo script, English SRT captions, and MP4 recording
```

## Generating fresh tasks with your own API key

Copy `.env.example` to `.env`, set `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `OPENAI_API_KEY`, and run `make all` (pass `--refresh-cache` to bypass `cache/llm/`).

## Known limitations

- No external model API key was configured in `.env` during submission build, so Stage 2 and Stage 4 generations were produced via the Antigravity coding agent fallback and stored in `cache/llm/` with deterministic prompt hashes (`make replay` remains identical, and live API execution works via `.env`).
- Tasks use Harbor's `shared` verifier mode (`[verifier].environment_mode = "shared"`) so `tests/test.sh` evaluates edits directly inside the `/app` working tree.
- Each task scopes changes to 1-3 source files within a single repository (`pallets/click`).

## Models and tools used

- **Target repository**: `pallets/click` tag `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, BSD-3-Clause), verified with its own `pytest` suite (`2,434` baseline tests passing inside `python:3.12-slim` with `less` installed).
- **Pipeline runtime and validation**: Python 3.14 (host) / 3.12 (containers), `harbor==0.25.0` (`nop` and `oracle` agents), Docker Desktop, `pytest==9.2.0` with JUnit XML reward parsing, `pyyaml`, `rich`, `python-dotenv`, and stdlib `ast`.
- **LLM layer and fallback**: `factory/llm.py` supports `google-genai`, `anthropic`, and `openai`; shipped `cache/llm/` artifacts were authored by Antigravity (`antigravity-coding-agent` / Gemini 4 Hydrogen) using the prompts in `factory/prompts/`.
- **Docs, deck, and video**: Mermaid sources, headless Google Chrome for PNG diagram export and PDF deck rendering, neural TTS (`edge-tts`, `en-US-AndrewNeural`) for narration audio, and `ffmpeg` for 1080p MP4 assembly.
