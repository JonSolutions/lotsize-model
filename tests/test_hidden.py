"""
Hidden verifier tests for lotsize-model-repair.

Exercises the repaired package at /app/lotplan through BOTH required
public interfaces (module call and CLI), checks each returned plan with
an independent feasibility checker (not trusting the plan's own
reported "setup" flags or "ending_inventory" values), and compares the
true recomputed cost against an independently derived optimum.

Isolation: this test file (and the pytest process running it) never
imports anything from /app and never calls lotplan code in-process.
Every invocation of the repaired package happens in a separate
subprocess that has dropped privileges to the unprivileged "solver"
account before exec'ing _agent_runner.py, which is the only module
that touches /app/lotplan. A poisoned solver.py therefore cannot
observe or modify anything the root grading process (this file,
test.sh, /logs/verifier) owns.
"""
import grp
import json
import os
import pwd
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

import generator  # noqa: E402
import oracle  # noqa: E402
from feasibility_checker import check_plan  # noqa: E402

COST_TOL = 1e-2
SOLVER_USER = "solver"
WORK_DIR = Path("/tmp/lotplan_work")
RUNNER = str(Path(__file__).parent / "_agent_runner.py")

INSTANCES = list(generator.hidden_instances())


def _drop_priv():
    """preexec_fn: runs in the forked child before exec, dropping this
    process from root to the unprivileged solver account -- clearing
    supplementary groups first so no root-owned group membership
    survives into the agent-code subprocess."""
    pw = pwd.getpwnam(SOLVER_USER)
    os.setgroups([])
    os.setgid(pw.pw_gid)
    os.setuid(pw.pw_uid)


def _run_agent(mode, instance):
    """Write `instance` to a scratch file, run _agent_runner.py in the
    given mode as the unprivileged solver user, and return the decoded
    plan. WORK_DIR is created and chown'd to solver:solver by
    test.sh before pytest starts, so the dropped-privilege subprocess
    can create its own output file there."""
    token = uuid.uuid4().hex
    in_path = WORK_DIR / f"{token}_in.json"
    out_path = WORK_DIR / f"{token}_out.json"
    in_path.write_text(json.dumps(instance))
    os.chmod(in_path, 0o644)

    subprocess.run(
        [sys.executable, RUNNER, mode, str(in_path), str(out_path)],
        preexec_fn=_drop_priv,
        check=True,
        capture_output=True,
        text=True,
        timeout=300,
    )
    return json.loads(out_path.read_text())


@pytest.mark.parametrize("name,instance,exact", INSTANCES, ids=[n for n, _, _ in INSTANCES])
def test_module_interface_feasible_and_optimal(name, instance, exact):
    plan = _run_agent("module", instance)

    ok, violations, true_cost = check_plan(instance, plan)
    assert ok, f"{name}: plan is not physically feasible: {violations}"

    optimum = oracle.true_optimum(instance, exact)
    assert optimum is not None, f"{name}: independent oracle found no feasible plan (unexpected)"
    assert true_cost <= optimum + COST_TOL, (
        f"{name}: true cost {true_cost} exceeds independently computed "
        f"optimum {optimum} by more than tolerance {COST_TOL}"
    )


def test_cli_interface_matches_module_interface():
    name, instance, exact = INSTANCES[2]  # small-1

    cli_plan = _run_agent("cli", instance)
    module_plan = _run_agent("module", instance)

    ok_cli, viol_cli, cost_cli = check_plan(instance, cli_plan)
    ok_mod, viol_mod, cost_mod = check_plan(instance, module_plan)
    assert ok_cli, f"CLI plan infeasible: {viol_cli}"
    assert ok_mod, f"module plan infeasible: {viol_mod}"
    assert abs(cost_cli - cost_mod) <= COST_TOL, (
        "CLI and module interfaces disagree on cost: "
        f"{cost_cli} vs {cost_mod}"
    )


def test_determinism():
    name, instance, exact = INSTANCES[4]  # medium-1

    plan_a = _run_agent("module", instance)
    plan_b = _run_agent("module", instance)

    ok_a, _, cost_a = check_plan(instance, plan_a)
    ok_b, _, cost_b = check_plan(instance, plan_b)
    assert ok_a and ok_b
    assert abs(cost_a - cost_b) <= 1e-6, "repeated solve() calls on identical input disagree"


def test_output_numeric_validity():
    import math
    name, instance, exact = INSTANCES[0]
    plan = _run_agent("module", instance)

    def check_finite(x):
        assert isinstance(x, (int, float))
        assert not (isinstance(x, float) and (math.isnan(x) or math.isinf(x)))

    check_finite(plan["objective"])
    for item in plan["items"]:
        for v in item["production"] + item["ending_inventory"]:
            check_finite(v)
        for v in item["setup"]:
            assert v in (0, 1)
