# Demo video narration script (Chetan)

Target duration: under 3 minutes. Voice: macOS `say -v Rishi` (recorded cleanly into `video/narration.aiff` and muxed into the demo MP4).

## Scene 1: 01_title
Hi, I am Chetan. I built a self-checking coding task factory for pallets/click. It produces 5 validated Harbor tasks with a 95.6 percent mutation kill rate and byte-identical offline replay.

## Scene 2: 02_pipeline
The factory runs six stages: AST analysis of click, twelve feature proposals, upstream collision checks against release 8.5.1 and main, task generation, seven automated validation gates with a two-round repair loop, and reporting.

## Scene 3: 03_replay
Running make replay rebuilds every task from cached prompt hashes with no API key required. Three candidates fail the upstream collision gate right away, and five diverse tasks across distinct modules and categories advance.

## Scene 4: 04_nop
Next we run Harbor's nop agent. All 2434 existing baseline click tests pass, while every new feature test fails cleanly, yielding a verified reward of 0.0.

## Scene 5: 05_oracle
Running Harbor's oracle agent applies the reference git patch, passes every baseline regression test and every new feature test, and records a reward of 1.0 across three consecutive trials.

## Scene 6: 06_mutation
To prove the feature tests catch bugs, AST mutation testing injects up to 25 broken code variants per task inside Docker, killing 108 of 113 mutants, or 95.6 percent overall.

## Scene 7: 07_variation
We also run every feature test suite against every other task's solution in a 5 by 5 cross-task matrix. Only the diagonal scores 1.00, while every off-diagonal pair scores 0.00.

## Scene 8: 08_quickstart
Judges can reproduce everything from a fresh clone with make replay or docker compose run factory make validate. Known limits include single-repo scope and agent-fallback cache generation when no API key is configured. Thank you.
