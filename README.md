# lotsize-model-repair

## Difficulty

Capacitated multi-item, multi-period lot-sizing (CLSP) is a standard
production-planning problem: decide how much of each item to produce in
each period, sharing one machine's capacity, trading off setup cost
against holding cost, without ever missing demand or overrunning
capacity. It's the kind of model an operations-research or
production-planning engineer builds and maintains for a real factory's
MRP system.

The package under repair still runs and still reports "optimal" plans --
nothing crashes. That's what makes it dangerous: the defects are silent,
and one of them cannot be fixed by pattern-matching the others.

1. The starting-inventory variable is left free instead of pinned to the
   input's given `initial_inventory`, letting the solver manufacture
   stock that was never on hand and understate cost.
2. The shared per-period capacity constraint omits setup/changeover time
   entirely, so a plan can be reported as capacity-feasible by the model
   while it would actually overflow real machine capacity.
3. The package has no notion of setup carryover. `instruction.md` states
   that if an item is produced in two immediately consecutive periods,
   the second period is a continuation, not a new changeover, and draws
   no changeover time. Correctly implementing that requires introducing
   a new changeover quantity linked to production continuity, not just
   adding a missing term to the existing capacity row. An agent who
   fixes defect 2 by naively charging changeover time on every producing
   period (mirroring how setup cost is charged, which genuinely is
   charged every producing period) has not implemented defect 3's rule,
   and still fails.

All three have to be found and corrected together. This was checked
directly during authoring, not assumed:

- The buggy package as shipped fails 11 of 13 hidden-suite checks.
- Fixing only the inventory anchor (defect 1) still fails 5 of 13.
- Fixing the inventory anchor and the capacity omission, but naively
  (charging changeover time every producing period rather than only on
  a genuine new changeover -- i.e. correcting defects 1 and 2 exactly as
  a solver would if they missed defect 3 entirely), still fails 2 of 13:
  specifically the two hand-crafted instances described below, whose
  capacity is deliberately tight enough that the true-optimal plan is
  infeasible under that naive, carryover-unaware capacity model.
- The reference fix (all three corrections) passes 13 of 13, with
  recomputed cost matching the independent oracle exactly on every
  instance.

Eight of the thirteen hidden instances are seeded synthetic data
generated deterministically from the disclosed model in
`instruction.md`. The other two (`carryover-1`, `carryover-2`) are
hand-crafted with deliberately tight capacity, added specifically
because the eight generated instances were checked empirically during
authoring and do *not* by themselves distinguish a carryover-unaware
capacity fix from a correct one -- without them, the naive fix above
would score reward 1.

## Reference solution

The reference fix (`solution/reference_model.py`, applied via
`solution/solve.sh`) makes three additions to the existing
constraint-generation code, with no change of solution technique -- the
package continues to build and solve a MILP with `scipy.optimize.milp`
(HiGHS):

1. An equality row is added per item pinning the starting-inventory
   decision variable `s[i,0]` to the input's `initial_inventory`.
2. A new continuous quantity `c[i,t]` (a genuine new changeover) is
   introduced per item/period, linked to the existing setup indicator
   `y[i,t]` by one inequality per item/period: `c[i,t] >= y[i,t] -
   y[i,t-1]` (with `y[i,-1]` taken as 0). Because `c[i,t]` only ever
   costs capacity and never helps the objective, the solver drives it
   down to exactly `max(0, y[i,t] - y[i,t-1])`.
3. The shared per-period capacity row now includes `setup_time * c[i,t]`
   alongside `production_time * x[i,t]`, instead of using `y[i,t]`
   directly. Setup cost in the objective is unchanged and still uses
   `y[i,t]` -- it is charged every producing period regardless of
   carryover, which only affects capacity.

The reference does not claim these are the only defects a solver could
locate, only that this fix satisfies the contract in `instruction.md`
exactly. It is cross-checked against a second, independently coded
formulation of the same three corrections (`tests/oracle.py`) that
shares no code with either the package under repair or this reference.

## Verification

The verifier runs in a separate, network-isolated container against
hidden instances that share no code with the package under repair or
the reference fix: eight deterministically seeded, two hand-crafted (see
Difficulty above).

Each returned plan is checked without trusting anything it reports about
itself:

- **Feasibility** is recomputed independently: real per-period setup
  occurrence and genuine new-changeover occurrence are both inferred
  from actual production quantities and their continuity across periods
  (not the plan's `setup` field), and the true inventory trajectory is
  recomputed from the input's own `initial_inventory` (not the plan's
  `ending_inventory`). Demand satisfaction, no-backlogging, and true
  capacity usage (production time plus new-changeover time under the
  carryover rule) are all checked against these recomputed values.
- **Objective correctness** is checked directly: the true cost is
  recomputed from the same recomputed values and compared against the
  plan's reported `objective`, not merely inferred from feasibility.
- **Cost optimality** is checked against an independently derived
  optimum: small instances (including both hand-crafted ones) use an
  exhaustive brute-force search over every setup pattern, with the
  changeover schedule computed as a deterministic function of each
  enumerated pattern, combined with a continuous LP for production and
  inventory (`tests/oracle.py:exact_oracle`); larger instances use a
  second, independently structured MILP formulation with different
  variable ordering, an inequality-pair balance encoding, and its own
  explicit changeover-linking constraint
  (`tests/oracle.py:cross_check_oracle`), solved with HiGHS.
- Both the module interface (`lotplan.solver.solve`) and the CLI
  (`python -m lotplan.cli`) are exercised, plus a determinism check.

Tolerances are absolute and fixed relative to the generator's scale
(costs in the tens to hundreds, quantities in the tens): `EPS = 1e-4`
for production/negative-value numerical noise, `BAL_TOL = 1e-3` for
inventory-balance and capacity-usage slack, `OBJ_TOL = 1e-2` for
reported-vs-recomputed objective and for cost-vs-independent-optimum
comparisons (`tests/feasibility_checker.py`, `tests/test_hidden.py`).

Execution isolation: `tests/test_hidden.py` (running as root, the same
process that eventually writes `reward.txt`) never imports or calls the
repaired package directly. Every invocation of `/app/lotplan` happens in
a subprocess that drops privileges to an unprivileged `solver` account
(created in `tests/Dockerfile`, uid 10001) before exec'ing
`tests/_agent_runner.py`, the only module that touches agent code.
`tests/test.sh` locks `/logs/verifier` to root-only (`chmod 700`) before
that subprocess ever runs and re-locks it after `reward.txt` is written,
so a poisoned `solver.py` cannot read, forge, or tamper with the reward
file or the CTRF report (`/logs/verifier/ctrf.json`, produced by the
pinned `pytest-json-ctrf` plugin).

All of the above (buggy = 11/13 fail, inventory-only fix = 5/13 fail,
naive carryover-unaware fix = 2/13 fail, reference = 13/13 pass) was
run locally in pure Python outside Docker/Harbor -- see
`authoring/evidence/validation_status.md` for exactly what was and
was not exercised inside a container.
