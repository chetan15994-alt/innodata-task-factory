# Harbor 0.25.0 inspection notes

Inspected directly from the installed `harbor==0.25.0` package (`harbor/models/task/config.py`, `harbor/models/task/task.py`, `harbor/models/task/paths.py`, `harbor/models/task/verifier_mode.py`, `harbor/agents/nop.py`, `harbor/agents/oracle.py`, `harbor/verifier/verifier.py`, `harbor/trial/single_step.py`, `harbor/trial/trial.py`, and `harbor/lint/task.py`).

## Task directory layout

```
tasks/<task-id>/
├── instruction.md
├── task.toml
├── environment/
│   └── Dockerfile
├── solution/
│   ├── solution.patch
│   └── solve.sh
└── tests/
    ├── test_feature.py
    ├── fail_to_pass.json
    ├── pass_to_pass.json
    └── test.sh
```

## `task.toml` schema (`TaskConfig`)

- `schema_version = "1.4"` (root field; legacy `version` is migrated to `schema_version`).
- `[task]` (`PackageInfo`, optional): `name` in `org/name` format (`chetan15994-alt/<task-id>`), `version`, `description`, `authors`, `keywords`.
- `[metadata]`: free-form dictionary (`repo`, `base_commit`, `base_tag`, `language`, `license`, `category`, `difficulty`, `generator`).
- `[verifier]`: `timeout_sec` (default `600.0`), optional `environment_mode` (`"shared"` or `"separate"`, defaults to `"shared"` when `verifier.environment` is unset), optional `network_mode` (`"no-network"`, `"public"`, `"allowlist"`).
  - Note on `environment_mode`: coding tasks where agents edit `/app` in place require `"shared"` mode so `/tests/test.sh` executes against the modified working tree.
  - Note on `network_mode`: `harbor` supports `network_mode = "no-network"` via `docker-compose-egress-control.yaml` (Linux containers only) or default `"public"`. Tests themselves make zero network calls.
- `[agent]`: `timeout_sec` (e.g. `1800.0`).
- `[environment]`: `build_timeout_sec` (default `600.0`), optional `workdir` (defaults to Dockerfile `WORKDIR`).

## Oracle and Nop agent execution

- `nop` (`NopAgent`): performs no setup or run actions; the verifier executes against the unmodified environment.
- `oracle` (`OracleAgent`): uploads `solution/` into `/solution` inside the container, sets `+x` on `/solution/solve.sh`, and executes `/solution/solve.sh` logging stdout to `/logs/agent/oracle.txt`.
- `solution/solve.sh` runs `git apply /solution/solution.patch` inside the repo directory (`/app`).

## Verifier and reward computation

- `Verifier.verify()` removes any stale `/logs/verifier/reward.{txt,json}`, uploads `tests/` to `/tests`, runs `chmod +x /tests/test.sh`, executes `/tests/test.sh` capturing stdout to `/logs/verifier/test-stdout.txt`, and reads `/logs/verifier/reward.txt` (a single finite float) or `/logs/verifier/reward.json`.
- Note on `harbor lint`: `UNPINNED_PYTHON_DEPENDENCY` requires pinned versions in `Dockerfile` (`pytest==9.2.0`). `SHARED_VERIFIER` warns when verifier runs in `"shared"` mode; we record `[metadata.harbor.lint] ignore = ["shared-verifier"]` or document this explicitly since in-place code modification tasks require shared container grading in Harbor 0.25.0.

## CLI invocation

```bash
harbor run -p tasks/<task> -a nop    -k 1 -o out/runs/<task>/nop    --no-delete -y
harbor run -p tasks/<task> -a oracle -k 1 -o out/runs/<task>/oracle --no-delete -y
```
