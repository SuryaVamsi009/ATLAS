# ATLAS coding standards

Distilled from recurring tron review findings. The tron **Standards** axis
checks diffs against this file first; the generic smell baseline applies
only where this file is silent. Items marked *(target)* are known open
issues — new code must move toward them, and reviewers flag regressions.

## Option-chain keys (canonical, one builder)

- All option-chain lookups/builds go through `leg_key(strike, option_type,
  expiry)` from `atlas/backtest/engine.py`: `"{int(strike)}_{CE|PE}_{expiry_iso}"`
  (e.g. `24000_CE_2026-01-13`). Never hand-format keys (`f"{strike}_{type}"`,
  float strikes, missing expiry) — mismatched formats silently price legs at 0.
- Per-leg expiry must be read from the leg itself inside loops; never reuse a
  leaked loop variable across legs.

## Exit-sign conventions (signed, consistent)

- `_check_exit` and `_close_position` must use the *same signed quantity*:
  position value = long legs − short legs. Unsigned price sums are bugs.
- Credit positions: value and stop/target live in the net_debit convention
  (credit stop is **negative**, below the negative entry credit; target is
  above it toward zero). Legacy positive buy-back stop levels are normalized
  by negation at check time — do not reintroduce positive credit stops.
- Stop fills: apply intrabar slippage adversely (worse than the stop level)
  using the signed fill price.

## Determinism

- Never seed randomness with the salted built-in `hash()` (varies per
  process via PYTHONHASHSEED). Use `random.Random(seed)` or hashlib-derived
  seeds so mock backtests are reproducible run-to-run.

## Costs & reference data

- *(target)* Engine costing must come from dated `ReferenceDataManager`
  charge configs (era-appropriate STT/fees), not a single hardcoded 2026
  config and not a private copy inside the engine.
- Reference-data expiry helpers must use the era's actual exchange calendar,
  not hardcoded weekday assumptions. *(target)*

## Storage & schemas

- Guard calls to not-yet-implemented storage methods (`hasattr` checks) so
  backtests degrade to mocks instead of crashing.
- One schema per dataset: `storage.py` and `experiment_registry.py` must not
  define incompatible schemas for the same store. *(target)*

## Tests

- Assertions must never live inside `if signal:` / optional guards — a test
  that passes when its assertion never runs is a failed test (see #127).
- Regime/KPI computations must be forward-only: a tag computed at trade date
  `t` must be identical whether bars after `t` are loaded or not.
- Every behaviour fix ships a regression test that would have failed before
  the fix (entry → exit end-to-end pricing included where keys are involved).
- Validation battery (null/stress/optopsy checks) must actually vary its
  inputs and execute its cross-checks — vacuous tests are bugs. *(target)*

## Time & journal

- All timestamps are timezone-aware (`zoneinfo`, Asia/Kolkata for market
  bars); no naive `datetime.fromtimestamp` on epoch data. *(target)*
- Journal ledger updates apply to the matched entry, not only the last one;
  exit P&L must use the real exit price, never fall back to entry fill. *(target)*

## Dependencies & workflows

- Every third-party import in first-party code is declared in
  `pyproject.toml` [project] dependencies — no relying on transitive deps.
- GitHub workflows: pin actions to full commit SHAs (version in comment),
  pin pip installs via a committed requirements file with `--require-hashes`
  **including the full transitive closure** (verify with a dry-run install),
  and scope `contents: write` to the job that commits.

## General

- `ruff check .` clean; `mypy` clean on touched packages; full
  `pytest -q` green before requesting review, with the count reported.
- Secrets never in code, workflows, or chat — env-var pointers only.
