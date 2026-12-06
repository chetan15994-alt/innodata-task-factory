# Demo video narration script (Chetan)

Target duration: under 3 minutes. Voice: neural TTS (`edge-tts`, `en-US-AndrewNeural`, rate `-6%`) with sentence-level pause pacing, muxed cleanly into the 1080p MP4.

## Scene 1: 01_title
Hi, I am Chetan. I built a self-checking coding task factory for Pallets Click, pinned to release eight point five point one. From a single release commit, it generates 5 validated Harbor tasks, with a 95.6 percent mutation kill rate, and byte-identical offline replay.

## Scene 2: 02_pipeline
Here is how the six-stage pipeline works. First, Stage 1 maps Click's public API and test suite using Python AST analysis, and Stage 2 proposes twelve candidate features. Next, Stage 3 filters out upstream duplicates, selects five orthogonal tasks, builds full packages via git diff, and validates everything across seven automated gates with a two-round repair loop.

## Scene 3: 03_replay
When we run make replay, the entire factory rebuilds every task deterministically from cached prompt hashes, with no API key required. Three candidates are automatically rejected by the upstream collision check against release eight point five point one and main, while five diverse tasks across separate modules advance.

## Scene 4: 04_nop
Next, let us verify baseline integrity using Harbor's nop agent. Inside an isolated Docker container, all 2434 existing Click regression tests pass cleanly, while every new feature test fails as expected, yielding a verified reward of zero point zero.

## Scene 5: 05_oracle
Now, running Harbor's oracle agent applies the reference git patch. Every baseline test and every new feature test passes cleanly, recording a consistent reward of one point zero across three independent trials.

## Scene 6: 06_mutation
Passing the reference patch is not enough if the test suite misses real edge cases. To prove test quality, Gate 5 mutates up to twenty-five AST variants per task inside Docker, killing 108 of 113 broken implementations, or 95.6 percent overall.

## Scene 7: 07_variation
To verify that all five tasks are genuinely distinct, we evaluate every feature test suite against every other task's solution, building a five-by-five cross-task matrix. Only the diagonal scores one point zero zero, while all twenty off-diagonal pairs score zero point zero zero.

## Scene 8: 08_quickstart
Judges can run the offline unit suite with make test, rebuild every package with make replay, or run full Docker validation with a single compose command. Honest limits include our single-repository focus on Click, and cached agent generation when no API key is configured. Thank you for watching.
