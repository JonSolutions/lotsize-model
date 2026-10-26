# Assertion-to-instruction traceability

| ID | Verifier assertion | Instruction.md basis | Status |
|---|---|---|---|
| A-001 | plan feasible: inventory never negative, demand met | "Inventory can never go negative" (Constraints, inventory balance) | PASS |
| A-002 | starting inventory fixed to input's initial_inventory | "the carried-in stock is exactly the item's `initial_inventory` from the input -- it is fixed data, not a value the plan is free to choose" | PASS |
| A-003 | true capacity usage (production time + genuine new-changeover time) <= capacity_per_period | "The production time of everything produced that period always draws on it. Changeover time draws on it only for items beginning a new production run that period ... The sum of production time and changeover time drawn in a period must not exceed that period's `capacity_per_period`" | PASS |
| A-003a | a period is a "new run" only if the item was not produced in the immediately preceding period; period 0 always counts as new if active; two consecutive producing periods for the same item draw changeover time only once | "an item begins a new run in a period if it is produced that period but was not produced in the immediately preceding period (the first period of the horizon counts as a new run ...) ... the second period is a continuation, not a new run, and draws no changeover time" | PASS |
| A-004 | no production without a real setup (inferred from x>0) | "an item cannot have positive production in a period unless that period is marked as a setup period for that item" | PASS |
| A-005 | setup COST charged for every producing period regardless of carryover (independent of A-003a) | "Setup cost is charged for every period an item is produced, whether or not that period also draws changeover time against capacity -- the two are governed by separate rules" | PASS |
| A-006 | reported objective matches recomputed true cost within tolerance, and true cost <= independent optimum + tolerance | "A plan's reported objective must equal the true cost of what it actually produced and carried, computed by the rules above, not merely the number the plan states" + correctness requirements | PASS |
| A-007 | output schema: items[].{id,production,setup,ending_inventory}, objective, status | "Output" section, exact schema block | PASS |
| A-008 | numeric finiteness, setup in {0,1} | "Every returned number must be a finite JSON number" | PASS |
| A-009 | determinism across repeated solve() calls | "Identical input must produce an identical result" | PASS |
| A-010 | CLI interface produces same result as module interface | "Both of the following are part of the public contract and must keep working" (Interfaces section) | PASS |
| A-011 | generalization across hidden instances of varying size and capacity tightness (including the two hand-crafted, tight-capacity instances) | "The package must satisfy the constraints above on any input matching the schema described, not only on the examples you construct yourself" | PASS |

No graded assertion lacks a solver-visible instruction basis. No
instruction requirement is stated but left ungraded. A-003a and A-005
were added in this round specifically to trace the setup-carryover rule
(instruction.md's Capacity and Objective paragraphs) to the verifier
code that actually enforces it (`tests/feasibility_checker.py`'s
`new_changeover` vs. `setup` tracking) -- previously that rule existed
in the verifier's true-cost/true-capacity computation without an
explicit instruction sentence distinguishing it from ordinary setup
occurrence, which a prior review correctly flagged as a gap (see
`evidence/validation_status.md`, Round 3).

## Two fairness questions (per project spec Part II §3 / §13)

**Q1: Can a competent solver satisfy every sentence in instruction.md and
still receive reward 0 because of an unstated convention?**
No -- as far as checked locally. Every constraint the verifier enforces
(balance, no-backlogging, initial-inventory anchoring, capacity
including genuine-new-changeover time, the carryover/continuation rule,
setup-cost-per-active-period independent of carryover, setup linking,
objective-matches-true-cost, output schema, finiteness, determinism) is
stated in instruction.md in words, not just implied by the reference
implementation's incidental behavior. Not yet reviewed by a second
person or tested against an actual agent transcript.

**Q2: Can a solver receive reward 1 without solving the substantive
scientific problem?**
No, based on the ablation evidence in `baseline_matrix.md`: a
schema-satisfying trivial output fails immediately; fixing only the
initial-inventory anchor still fails 5 of 13 hidden checks; fixing the
initial-inventory anchor and the capacity omission but *naively* --
charging changeover time on every producing period instead of
implementing the carryover/continuation rule -- still fails 2 of 13,
specifically the two hand-crafted instances (`carryover-1`,
`carryover-2`) whose capacity is deliberately tight enough that the
true-optimal plan is infeasible under that naive model. This was
measured directly, not assumed: without those two hand-crafted
instances, the naive fix would score reward 1, since the eight randomly
generated instances do not by themselves distinguish it from a correct
fix (see `baseline_matrix.md`). Not yet stress-tested with a deliberate
cheat suite against the sealed verifier container (see
`validation_status.md`).
