"""
Independent feasibility/cost checker for a submitted lot-sizing plan.

Does NOT trust the submitted "setup" flags -- a real setup is inferred
from whether production actually occurred (x[i,t] > EPS), so a solver
cannot game the checker by reporting setup=0 while still producing.
Does NOT trust the submitted "ending_inventory" values either -- they
are recomputed from scratch via the balance equation starting from the
instance's own given initial_inventory, and compared to what was
reported. Does NOT trust the submitted "objective" either -- it is
recomputed independently and compared against what was reported.

Setup cost is charged for every period an item is produced. Setup/
changeover TIME drawn against shared capacity is charged only for a
genuinely new changeover: a period where the item starts production
having not been produced in the immediately preceding period (period 0
always counts as new if active). Producing the same item in two
consecutive periods carries the changeover over for free on the second
period; it is not paid again.

Tolerances (all absolute, chosen relative to the random instance
scales produced by tests/generator.py -- costs in the tens/hundreds,
quantities in the tens):
  EPS       = 1e-4  -- production/negative-value numerical noise floor
  BAL_TOL   = 1e-3  -- inventory-balance and capacity-usage slack
  OBJ_TOL   = 1e-2  -- reported objective vs. recomputed true cost
"""
EPS = 1e-4
BAL_TOL = 1e-3
OBJ_TOL = 1e-2


def check_plan(instance, plan):
    violations = []
    items = instance["items"]
    T = int(instance["periods"])
    capacity = instance["capacity_per_period"]

    if plan.get("status") != "optimal":
        return False, ["status is not 'optimal'"], None

    by_id = {it["id"]: it for it in plan.get("items", [])}
    missing = [it["id"] for it in items if it["id"] not in by_id]
    if missing:
        return False, [f"missing items in output: {missing}"], None

    true_cost = 0.0
    recomputed_setup = {}       # (item_id, t) -> 0/1, charged every active period
    recomputed_changeover = {}  # (item_id, t) -> 0/1, charged only on a new changeover

    for item in items:
        pid = item["id"]
        out = by_id[pid]
        production = out.get("production")
        ending_inv = out.get("ending_inventory")
        if production is None or ending_inv is None:
            violations.append(f"{pid}: missing production/ending_inventory")
            continue
        if len(production) != T or len(ending_inv) != T:
            violations.append(f"{pid}: production/ending_inventory wrong length")
            continue

        prev_inv = item["initial_inventory"]
        prev_x = 0.0  # nothing was running immediately before period 0
        for t in range(T):
            x = production[t]
            if x < -EPS:
                violations.append(f"{pid} t={t}: negative production {x}")
            x = max(x, 0.0)
            active = x > EPS
            setup = 1 if active else 0
            new_changeover = 1 if (active and prev_x <= EPS) else 0
            recomputed_setup[(pid, t)] = setup
            recomputed_changeover[(pid, t)] = new_changeover
            true_cost += item["setup_cost"] * setup

            s = prev_inv + x - item["demand"][t]
            if s < -EPS:
                violations.append(
                    f"{pid} t={t}: inventory balance would go negative "
                    f"(unmet demand or backlog), computed ending stock {s:.4f}"
                )
                s = max(s, 0.0)
            reported = ending_inv[t]
            if abs(reported - s) > BAL_TOL:
                violations.append(
                    f"{pid} t={t}: reported ending_inventory {reported} "
                    f"does not match balance-derived value {s:.4f} "
                    f"(check starting-inventory handling)"
                )
            true_cost += item["holding_cost"] * s
            prev_inv = s
            prev_x = x

    for t in range(T):
        used = 0.0
        for item in items:
            pid = item["id"]
            out = by_id[pid]
            production = out.get("production") or [0.0] * T
            x = max(production[t] if t < len(production) else 0.0, 0.0)
            used += item["production_time"] * x
            used += item["setup_time"] * recomputed_changeover.get((pid, t), 0)
        if used > capacity[t] + BAL_TOL:
            violations.append(
                f"period {t}: true capacity usage {used:.4f} "
                f"(production time + new-changeover time) exceeds "
                f"capacity {capacity[t]} -- capacity constraint is violated "
                f"in reality even though the plan was reported optimal"
            )

    reported_objective = plan.get("objective")
    if reported_objective is None:
        violations.append("plan is missing a top-level 'objective' value")
    elif abs(float(reported_objective) - true_cost) > OBJ_TOL:
        violations.append(
            f"reported objective {reported_objective} does not match the "
            f"recomputed true cost {true_cost:.4f} of what the plan actually "
            f"produced and carried"
        )

    ok = len(violations) == 0
    return ok, violations, true_cost
