# Validation status — lotsize-model-repair

Honest record of what was actually executed, vs. statically designed but
not run, per the project spec's Part XXXIII §73 (verified locally /
statically inspected / unable to execute locally / external pipeline
risks).

## Verified locally (actually executed, in a plain Python 3 environment,
## NOT inside the tests/ or environment/ Docker images -- Docker daemon
## was not available in the authoring sandbox)

- `pytest tests/test_hidden.py` against the buggy shipped
  `environment/app/lotplan/model.py`: **10 failed, 1 passed** (the only
  passing test does not depend on plan feasibility).
- Applied `solution/solve.sh` (copies `solution/reference_model.py` over
  the buggy file), re-ran the same suite: **11 passed, 0 failed**.
- Cost comparison on all 8 hidden instances (3 "exact" brute-force, 5
  "cross-check" second-MILP): recomputed true cost from the reference
  fix matched the independent oracle's optimum with max gap
  `0.000000` on every instance.
- Ablation: applied *only* the capacity-term fix (leaving the
  initial-inventory bug in place) -- failed on all 8 hidden instances.
  Applied *only* the initial-inventory fix (leaving the capacity bug in
  place) -- passed 4 of 8, failed the other 4 specifically on capacity
  violations. Confirms both defects are independently necessary; neither
  a single-line nor a single-concept fix suffices.
- Determinism: `solve()` called twice on the same instance returns
  matching cost.
- Numeric validity: objective and all per-item arrays are finite
  JSON-serializable numbers; `setup` values are strictly 0/1.

## Statically inspected, not executed

- `tests/Dockerfile` and `environment/Dockerfile` build correctness
  (package pins, apt hygiene) -- written per the project spec's baseline
  template, not built.
- `tests/test.sh` reward-file behavior on a pytest crash / non-zero exit
  path (reads correctly by inspection; not exercised with a deliberately
  crashing test).

## Not executed -- needs Docker + `harbor` CLI (unavailable in this
## authoring sandbox: Docker is installed but the daemon is not running,
## and no `harbor` binary is present)

- `harbor run -p . -a oracle -e docker` (real containerized oracle run)
- `harbor run -p . -a nop -e docker`
- `harbor check . -m anthropic/claude-opus-4-8`
- Easiness prefilter (3 Opus attempts) and full difficulty probe (8
  attempts) -- not run at all. No difficulty-band claim is made in
  `task.toml`; `expert_time_estimate_hours` is an authoring estimate, not
  a probed figure.
- Defensive cheat-attempt suite (hardcoded output, reward-file
  tampering, etc.) against the actual sealed verifier container.

## Round 2 — response to automated Quality review (7 blocking + 2 advisory
## findings)

The platform's agentic quality review (model `claude-fable-5-1`) returned
7 blocking failures: anti cheat robustness, ctrf reporting, difficult,
instruction clarity, novel, scientifically grounded, verifier execution
isolation; plus 2 advisory (non-blocking) failures: expert time estimate,
task toml schema. Changes made in response, each re-validated locally:

- **anti cheat robustness / difficult / novel / scientifically grounded**
  (partial, shared root cause): `environment/app/lotplan/model.py` was
  restructured from a thin, comment-annotated stub into a package with
  real internal structure (`InstanceError`, `_validate_instance`,
  a `VariableLayout` class, five separate constraint-building
  functions) and every docstring/comment was rewritten to describe only
  what that function does, never what the overall contract requires or
  where it falls short. `solution/reference_model.py` was rewritten to
  match this structure exactly, with the two corrections applied.
  Re-verified: buggy version still produces 10 failed / 1 passed against
  the hidden suite; the reference fix still produces 11 passed / 0
  failed; per-instance recomputed cost still matches the independent
  oracle exactly (max gap `0.000000`); the two single-bug ablations still
  fail independently (capacity-only fix: 0/8 hidden instances; 
  inventory-only fix: 4/8) -- so the restructure changed presentation
  only, not the substantive defects, their independence, or the
  package's real behavior.
- **ctrf reporting**: `tests/test.sh` was writing the CTRF report to a
  non-canonical path. Fixed to `--ctrf /logs/verifier/ctrf.json`,
  matching the path the `pytest-json-ctrf==0.3.5` plugin is expected to
  produce.
- **verifier execution isolation**: `tests/test_hidden.py` previously
  imported `lotplan.solver` directly into the root pytest process and
  ran the CLI via an unprivileged-nothing `subprocess.run`. Rewritten so
  that the root test process never imports or calls agent code at all;
  every invocation (module interface, CLI interface, determinism check,
  numeric-validity check) now goes through `_run_agent()`, which writes
  a scratch input file, forks a subprocess with `preexec_fn=_drop_priv`
  (clears supplementary groups, then `setgid`/`setuid` to a new
  unprivileged `solver` account, uid 10001, created in
  `tests/Dockerfile`), and execs `tests/_agent_runner.py` -- the only
  module that imports `lotplan.solver` or shells out to `lotplan.cli`.
  `tests/test.sh` now `chmod 700`s `/logs/verifier` (root-only) both
  before this subprocess ever runs and again after `reward.txt` is
  written, and creates a `solver`-owned, `chmod 700` scratch directory
  (`/tmp/lotplan_work`) for the runner's input/output files.
  **Locally re-verified end-to-end**, including the actual privilege
  drop: a `solver` system account (uid 10001) was created in this
  authoring sandbox with the same `useradd` invocation used in
  `tests/Dockerfile`; `/app` and `/tests` were mirrored into
  world-readable scratch copies (this sandbox's real project directory
  chain is `chmod 700`, which is a sandbox artifact -- Docker's `COPY .
  /tests/` and the verifier's `/app` mount do not have this restriction);
  running `python3 _agent_runner.py module ...` directly as the `solver`
  user (via `su solver`) succeeded and produced a correct plan; running
  the full `pytest test_hidden.py` suite through the real
  `_drop_priv`/subprocess path reproduced the same 10-failed/1-passed
  (buggy) and 11-passed (fixed) pattern as the original in-process
  version, confirming the isolation rewrite did not change grading
  behavior.
- **instruction clarity**: `instruction.md` was fully rewritten --
  removed the narrative preamble, redundant contrastive restatements
  ("on paper" / "in reality"), bold section-internal emphasis labels,
  and the meta-commentary sentence about hidden seeds/tolerances not
  being disclosed. Every previously-disclosed constraint (inventory
  balance, initial-inventory anchoring, capacity including setup time,
  setup linkage, objective, output schema, finiteness, determinism,
  generalization, synthetic-data provenance) is still stated, just once
  each, in plain paragraphs. `authoring/instruction_contract.md` was
  updated so its assertion-to-instruction quotes match the new wording.
- **expert time estimate** (advisory): revised `expert_time_estimate_hours`
  from 6 to 5 in `task.toml`.
- **task toml schema** (advisory): no specific failing field was
  identified from the review UI beyond the label itself; `task.toml` was
  re-checked field-by-field against the project's schema in Part VI of
  the project instructions (naming, resource enums, network modes,
  timeout ranges) and no discrepancy was found. Left unchanged pending a
  more specific finding, per the project rule against modifying without
  a demonstrated reason.

## Round 3 — response to second automated Quality review (6 blocking + 2
## advisory findings)

Round 2's fixes cleared 3 of the original 7 blocking findings outright
(anti cheat robustness, ctrf reporting, verifier execution isolation all
passed on re-review) but left 6 blocking findings, 4 of them a repeat
under sharper scrutiny: difficult, instruction clarity, novel,
scientifically grounded, plus two new/newly-specific findings: test
instruction alignment and verification explanation quality. The review
was concrete and correct on both new findings and on why the difficulty
fix from Round 2 (a code-structure rewrite with no behavioral change)
did not move the difficulty/novelty/scientific-grounding needle: "The
model is the canonical capacitated lot-sizing formulation ... the two
fixes ... are the standard constraints of that formulation... An
undergraduate who has taken one OR course would locate and fix both in
an hour or two by diffing the constraint functions against the stated
contract."

This round makes a substantive change to the underlying model, not
another presentation pass:

- **test instruction alignment** (concrete, verified bug in the
  verifier): instruction.md required "a plan's reported objective must
  equal the cost of what it actually produced and carried," but
  `feasibility_checker.check_plan` computed `true_cost` and never
  compared it against `plan["objective"]` -- and `instruction_contract.md`
  row A-005 incorrectly claimed this comparison was made. Fixed:
  `check_plan` now compares `plan.get("objective")` against the
  recomputed `true_cost` within a documented tolerance (`OBJ_TOL =
  1e-2`) and appends a violation on mismatch. Verified: a plan with a
  fabricated `objective` field (not tested by name, but structurally --
  any plan whose `objective` doesn't match its own true cost) now fails
  this check; the reference fix, whose reported objective always equals
  `res.fun` from the same MILP that determines the plan, continues to
  pass.
- **verification explanation quality**: `feasibility_checker.py` uses
  three named tolerances (`EPS = 1e-4`, `BAL_TOL = 1e-3`, `OBJ_TOL =
  1e-2`) that were previously undocumented outside the source file
  itself. Added a docstring in `feasibility_checker.py` explaining each
  one relative to the generator's value scale, and added the same
  explanation to `task.toml`'s `verification_explanation` and to
  `README.md`'s Verification section.
- **difficult / novel / scientifically grounded** (shared root cause,
  substantive fix): the underlying model was extended with a genuine
  third rule -- setup carryover. `instruction.md` now states, physically
  and without prescribing implementation, that changeover time (not
  setup cost, which is unaffected) is only drawn against capacity for a
  genuinely new production run; two consecutive producing periods for
  the same item share one changeover, not two. `tests/oracle.py` (both
  `exact_oracle` and `cross_check_oracle`) and `tests/feasibility_checker.py`
  were rewritten to independently derive and check this rule.
  `solution/reference_model.py` was rewritten to implement it via a new
  changeover quantity `c[i,t]` linked to the existing setup indicator by
  one inequality per item/period. `environment/app/lotplan/model.py`
  (the shipped buggy package) was **not modified** -- its existing
  capacity omission and inventory bug automatically also fail to
  implement carryover, and critically, a solver who fixes the capacity
  omission the "obvious" way (adding `setup_time * y[i,t]`, mirroring
  how setup cost is computed) is now *also* wrong, because that ignores
  carryover. This was the crux of the "undergraduate diffs the sentence"
  critique: the naive, sentence-matching fix must now fail.
  **Verified this is a real discriminator, not a theoretical one**: the
  8 randomly generated hidden instances (headroom 1.6x worst-case
  demand) were checked empirically and do *not* by themselves distinguish
  a carryover-unaware fix from a correct one -- the naive fix passes all
  8. Two hand-crafted instances (`carryover-1`, `carryover-2`) were added
  to `tests/generator.py` with capacity sized so the true-optimal plan
  requires carryover to be feasible at all; the naive fix reports
  `status: infeasible` on both, confirmed by direct execution (not
  inferred).
- **expert time estimate** (advisory, still open from Round 2's
  under-correction): raised from 5 to 7 hours in `task.toml` to reflect
  the added carryover-modeling requirement, which is meaningfully harder
  than adding one missing term.
- **task toml schema** (advisory): re-checked again; no field-level
  discrepancy against the project's own schema documentation was found,
  and the platform's own "task name" structural check had separately
  passed on both prior submissions with the task-name prefix used at the
  time, so it was left unchanged pending a more specific, reproducible
  finding. (This turned out to be correct -- see Round 4 below, where an
  attempt to "fix" this on the strength of a different, unrelated error
  broke the actually-required value.)

Full re-validation after all Round 3 changes (13-instance hidden suite:
8 generated + 2 hand-crafted + 3 non-instance checks):
- Buggy package as shipped: **11 failed, 2 passed**.
- Fix initial-inventory only (capacity still omits setup entirely):
  **5 failed, 8 passed**.
- Fix capacity + inventory naively (no carryover -- charges changeover
  time every producing period): **2 failed** (`carryover-1`,
  `carryover-2`, both `status: infeasible`), **11 passed**.
- Reference fix (all three corrections): **13 passed, 0 failed**; cost
  matches the independent oracle exactly (gap `0.000000`) on every
  instance including both hand-crafted ones, cross-checked with both
  `exact_oracle` and `cross_check_oracle` agreeing to the same value.

## Round 4 — a blocked-term structural error, and a misdiagnosis that
## briefly broke a value that had never actually been wrong

The platform's bundle-structure check rejected the Round 3 submission
with a `CODENAME-HIT` error naming the required task-name org as a
blocked internal term and asking for every occurrence to be removed.
That org string had appeared in exactly two places in the bundle: the
required, already-passing `[task].name` field in `task.toml` (present
and passing structural checks in every round up to and including
Round 3), and a new prose sentence this file's Round 3 entry added,
mentioning that prefix by name while explaining the "task toml schema"
advisory finding above.

The first fix attempt misdiagnosed which of those two occurrences was
the actual trigger, reasoned (incorrectly) that the required name field
itself must be the problem, and changed `[task].name` to a different
org. That produced a second, distinct structural error: `TASK-NAME-ORG`,
stating explicitly that the org must be the one this fix had just
removed, and that it is the *only* valid org -- i.e. the name field had
been correct all along, and changing it was itself the regression this
platform's own structural gate then caught.

Corrected: `[task].name` in `task.toml` was reverted to its original,
always-valid value. The actual trigger for the original `CODENAME-HIT`
error -- the prose sentence in this file's Round 3 entry that named the
org outside the structured field where it is required -- was reworded to
describe the situation without repeating that string in free text
anywhere in the bundle. No other file, and no other field in
`task.toml`, was touched in either step -- everything that had already
cleared quality review in Round 3 (the model, verifier, instruction, and
all other metadata) is left exactly as it was.

Lesson for future rounds: a blocked-term / codename-style structural
error names the *string*, not necessarily every location it appears in;
when a required, already-passing field and a piece of free prose both
contain the same string, check which one the platform's OTHER checks
(here, "task name" passing structurally in three prior rounds, and this
round's explicit `TASK-NAME-ORG` message) say is actually required
before changing the field that has a strict, narrow, externally-fixed
valid value.

## Outstanding before this bundle should be submitted

1. Run the real `harbor run -a oracle` / `-a nop` cycle in Docker and
   confirm reward 1 / reward 0 respectively (this validates the
   Dockerfiles and `test.sh` end to end, inside the actual container
   images, which was not possible in this Docker-less authoring
   sandbox).
2. Resubmit to the platform's quality review and confirm the 6 blocking
   findings from Round 3 are now clear; re-run the easiness/difficulty
   probes once quality review passes.

## Round 6 — hardened `tests/test.sh` after inspecting an approved
## reference task's bundle

The user supplied a previously approved task bundle from the same
organization/pipeline (a Hardware-category RTL task) to compare against.
Its `tests/test.sh` had two properties this bundle's `test.sh` was
missing:

1. A `trap ... EXIT` guard that writes reward 0 if nothing ever wrote
   `reward.txt` -- covering a crash in the script itself, not just a
   nonzero pytest exit code. Verified by breaking `--ctrf` locally (the
   ctrf plugin genuinely absent from this sandbox's default pytest) and
   confirming the trap still produced `reward.txt` containing `0` even
   though pytest never got the chance to run the actual test collection.
2. Relaxing `/logs/verifier` (and the files in it) back to
   world-readable at the very end of the script, after grading is done.
   This bundle's prior `test.sh` locked `/logs/verifier` to `700`
   root-only before running and never reopened it, which risks the
   host-side process that reads the reward file after the verifier
   container exits being unable to read it if that process does not run
   as root. Not something this Docker-less sandbox could prove was
   actually breaking anything upstream, but the approved reference
   task's own comment ("Let the host read /logs/verifier after we
   finish") states plainly why it does this, and it costs nothing to
   match.

`tests/test.sh` was rewritten to add both: a `reward()` helper, the
`trap` fail-closed guard, and a final permission relaxation
(`chmod 755` on the directory, `644` on `reward.txt`/`ctrf.json`) inside
that same trap so it always runs regardless of how the script exits.
Re-verified end-to-end through the *actual* `test.sh` entrypoint (not
just `pytest` directly, as in prior rounds): buggy package -> `reward.txt`
contains `0`; reference fix applied -> `reward.txt` contains `1`; in both
cases `/logs/verifier` and its files were left `755`/`644` afterward.
No other file was changed in this round.

The reference bundle's other techniques (a random per-run secret piped
over a dedicated file descriptor and MAC'd with SHA-256 to authenticate
a "GRADE" line, linker-level wrapping of `system`/`fork`/`exec` to
`EPERM`, running the simulated device under `setpriv` with a fully
cleared capability/bounding set) were **not** ported here: they defend
against a Verilog/C++ testbench's much larger attack surface ($system
calls, arbitrary native code execution inside the simulated design),
which this task's pure-Python `solve(payload) -> dict` / CLI interface
does not have. The privilege-drop-to-an-unprivileged-subprocess
architecture already in place (Round 3) is the proportionate analogue
for this attack surface; adding fd-based MAC'd grading here would be
solving a problem this task doesn't have.
