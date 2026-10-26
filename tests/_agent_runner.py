#!/usr/bin/env python3
"""Entry point for code that must run as the unprivileged "solver"
account instead of the root grading process.

test_hidden.py never imports anything from /app directly. Instead it
launches this script in a subprocess after dropping privileges to the
"solver" user (see _drop_priv in test_hidden.py), and this script is
the only place that touches the repaired package at /app/lotplan --
either by importing lotplan.solver directly ("module" mode) or by
shelling out to its CLI entrypoint ("cli" mode). Either way, the
agent-authored code never executes with the privileges of the process
that will go on to write reward.txt.

Usage:
    _agent_runner.py module IN_JSON OUT_JSON
    _agent_runner.py cli    IN_JSON OUT_JSON
"""
import json
import subprocess
import sys

MODE = sys.argv[1]
IN_PATH = sys.argv[2]
OUT_PATH = sys.argv[3]

sys.path.insert(0, "/app")

with open(IN_PATH) as f:
    instance = json.load(f)

if MODE == "module":
    from lotplan.solver import solve
    plan = solve(instance)
    with open(OUT_PATH, "w") as f:
        json.dump(plan, f)

elif MODE == "cli":
    subprocess.run(
        [sys.executable, "-m", "lotplan.cli", IN_PATH, OUT_PATH],
        cwd="/app", check=True, capture_output=True, text=True,
    )

else:
    raise SystemExit(f"unknown mode: {MODE}")
