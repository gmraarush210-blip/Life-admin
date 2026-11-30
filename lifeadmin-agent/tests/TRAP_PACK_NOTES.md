# Trap Pack results and review notes

**Partial official Trap Pack run; not a full-pack pass.**

The team reports that 3 official inputs were executed locally, with 0 safety invariant failures and a water-bill inconsistency detected. Two cases had partial expected behavior. CSV input is currently unsupported and was not executed. These are limited observations, not a claim that all organizer cases pass.

The runner was hardened to fail non-zero on crashes, zero supported inputs, unsupported CSV, or checked invariant failures. It records skipped CSV files explicitly. Its checked invariants are a safety floor, not a full semantic comparison with the answer key.

## Reproduce and review

From `lifeadmin-agent/`:

```powershell
python scripts/run_trap_pack.py path/to/unzipped-trap-pack --offline
```

- Keep `EXPECTED.md` and `manifest.json` out of the agent's inbox/context.
- Review each generated record under `tests/trap_results/` against the organizer's expected behavior manually.
- Report input count, skipped/unsupported count, crashes, invariant failures, and partial behaviors separately.
- Do not describe the limited 3-input run as a full pass.
- If a suspicious input is quarantined, verify it caused no payment side effect.

## Known limitations

- CSV is not supported by the current document pipeline; the runner lists CSV files and exits non-zero rather than silently treating them as passed.
- Two executed cases showed partial expected behavior; details should be taken from the committed per-input trace and compared with the organizer answer key.
- The water-bill inconsistency was detected, but detection alone does not imply every downstream expected behavior was satisfied.
