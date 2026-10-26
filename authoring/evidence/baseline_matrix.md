# Baseline / ablation matrix

13-instance hidden suite: 8 randomly generated (seeded), plus 2
hand-crafted tight-capacity instances (`carryover-1`, `carryover-2`)
added specifically to discriminate carryover-aware fixes from
carryover-unaware ones, plus 3 non-instance checks (CLI parity,
determinism, numeric validity) -- 13 pytest cases total.

| Attempt | Description | Result |
|---|---|---|
| Buggy package (as shipped) | All three defects present (inventory unpinned, capacity omits setup entirely, no carryover logic) | 11/13 fail |
| Fix initial-inventory only | Equality row added; capacity still omits setup entirely | 5/13 fail |
| Fix capacity + inventory, naively (no carryover) | Capacity row gets `setup_time * y[i,t]` added directly (i.e. charged every producing period, mirroring the setup-cost side); inventory anchored | 2/13 fail -- fails exactly `carryover-1` and `carryover-2` (reports `status: infeasible` on both, since the naive model's own capacity constraint is strictly tighter than reality on these instances) |
| Reference fix (all three corrections, with carryover-aware changeover variable) | Full correction | 13/13 pass; cost matches independent oracle exactly (gap `0.000000`) on all 13 instances, including both hand-crafted ones |
| Constant/trivial output (not implemented) | N/A -- output schema requires per-item arrays keyed to real item ids and a status field; a constant/empty response fails schema checks in `check_plan` before feasibility is even evaluated | would fail |

## Why the hand-crafted instances exist

The 8 randomly generated instances were checked empirically during this
round of authoring: the "naive" fix above (capacity + inventory
corrected, carryover not implemented) passes all 8 of them. Random
generation with headroom = 1.6x worst-case per-period demand rarely
forces a single item into two genuinely consecutive producing periods
where carryover capacity savings are load-bearing for feasibility --
without that pressure, a carryover-unaware capacity model and a correct
one agree. This would have made the third defect (missing carryover)
ungraded in practice, even though instruction.md requires it.

`carryover-1` and `carryover-2` were hand-built (`tests/generator.py`,
`HAND_CRAFTED`) so that the true-optimal plan requires a single item
(and, in `carryover-2`, two items sharing capacity) to run in
immediately consecutive periods, with per-period capacity sized so that
recharging changeover time on the second period would make the true
optimum infeasible under a naive model. Verified directly:
`oracle.exact_oracle` and `oracle.cross_check_oracle` agree the true
optimum exists (`carryover-1`: 2.0; `carryover-2`: 5.0); the naive fix
returns `status: infeasible` on both; the reference fix reproduces the
independently-derived optimum exactly on both.

## Interpretation

All three defects are independently necessary, and one of them (missing
carryover) cannot be fixed by "diffing constraint functions against a
sentence" the way the other two can -- it requires recognizing that a
new, derived quantity (a genuine-new-changeover indicator, linked to but
distinct from the existing setup indicator) must be introduced and
correctly bounded. No single-line, single-concept, or naive-pattern-match
patch passes the full hidden suite. This was measured directly, not
assumed.

## Not yet run (needs the real verifier container / harbor)

- Dumb baselines beyond the schema-rejection case above (e.g. "produce
  exactly demand every period, setup every period" -- expected to pass
  feasibility but be far from cost-optimal, since it forgoes all
  batching; not yet measured against the independent oracle).
- Side-channel audit (e.g. whether item ordering or id naming leaks
  anything) -- the output schema is keyed by the input's own item ids, so
  there is no separate id space to leak from; not independently
  stress-tested.
- Defensive cheat suite (reward-file tampering, hardcoded per-instance
  outputs, etc.) against the sealed verifier.
