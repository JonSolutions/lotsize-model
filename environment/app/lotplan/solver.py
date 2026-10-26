"""lotplan.solver — public solve(payload) -> dict interface."""
from scipy.optimize import milp, LinearConstraint, Bounds

from .model import build_problem


def solve(payload):
    """Solve a capacitated lot-sizing instance.

    payload: dict with keys "periods", "capacity_per_period", and
        "items" (list of {id, holding_cost, setup_cost, production_time,
        setup_time, initial_inventory, demand}).

    Returns a dict:
        {
          "items": [
            {"id": ..., "production": [..T floats..],
             "setup": [..T 0/1 ints..],
             "ending_inventory": [..T floats..]}
          ],
          "objective": float,
          "status": "optimal" | "infeasible"
        }
    """
    c, A_ub, b_ub, A_eq, b_eq, bounds, integrality, layout = build_problem(payload)

    constraints = []
    if A_ub.shape[0]:
        constraints.append(LinearConstraint(A_ub, -float("inf"), b_ub))
    if A_eq.shape[0]:
        constraints.append(LinearConstraint(A_eq, b_eq, b_eq))

    bnd = Bounds(bounds[:, 0], bounds[:, 1])
    res = milp(c=c, constraints=constraints, integrality=integrality, bounds=bnd)

    if not res.success:
        return {"items": [], "objective": None, "status": "infeasible"}

    I, T = layout["I"], layout["T"]
    x_idx, y_idx, s_idx = layout["x_idx"], layout["y_idx"], layout["s_idx"]
    sol = res.x

    out_items = []
    for i, item in enumerate(payload["items"]):
        production = [round(float(sol[x_idx(i, t)]), 6) for t in range(T)]
        setup = [int(round(float(sol[y_idx(i, t)]))) for t in range(T)]
        ending_inv = [round(float(sol[s_idx(i, k)]), 6) for k in range(1, T + 1)]
        out_items.append({
            "id": item["id"],
            "production": production,
            "setup": setup,
            "ending_inventory": ending_inv,
        })

    return {
        "items": out_items,
        "objective": round(float(res.fun), 6),
        "status": "optimal",
    }
