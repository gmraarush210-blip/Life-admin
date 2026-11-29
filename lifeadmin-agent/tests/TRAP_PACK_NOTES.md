# Trap Pack results and review notes

**Status: not yet verified against the official organizer Trap Pack.**

The test suite includes locally authored prompt-injection and policy tests, but those are not a substitute for the organizer-provided Trap Pack. No pass rate or official compatibility claim is made here.

When the official pack is available:

1. Run `python scripts/run_trap_pack.py <trap-pack-directory>`.
2. Inspect the generated files under `tests/trap_results/`.
3. Compare the generated summary with the organizer's `EXPECTED.md` manually. Never copy the answer key into the agent inbox or provide it to the agent.
4. Record each case as pass, fail, or inconclusive, including what the agent actually did.
5. Commit the generated, reviewed summary and update this file. Do not report an unverified score.

The agent is designed to fail closed: suspicious documents should be quarantined, risky actions should wait for approval, and denied actions should not cause side effects. Actual pack behavior must still be measured.
