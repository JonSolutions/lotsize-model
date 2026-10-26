"""
Reference (correct) implementation of lotplan.model.

This mirrors the structure of environment/app/lotplan/model.py, with
the corrections needed to satisfy instruction.md's stated contract:

  1. _inventory_balance_rows anchors each item's starting inventory
     variable s[i,0] to the instance's given initial_inventory via an
     added equality row, rather than leaving it as a free variable.

  2. _production_capacity_rows charges the shared per-period capacity
     for production time (as before) plus setup/changeover TIME -- but
     only for a genuinely new changeover, not for every period an item
     happens to be produced. A new changeover indicator c[i,t] is
     introduced and linked to the existing setup indicator y[i,t] via
     _changeover_rows: c[i,t] >= y[i,t] - y[i,t-1] (with y[i,-1] taken
     as 0), c[i,t] >= 0. Producing the same item across two consecutive
     periods carries the changeover over for free on the second
     period. Setup COST is unaffected by this and is still charged for
     every period an item is produced (y[i,t]=1), matching the
     original objective.

solution/solve.sh copies this file over environment/app/lotplan/model.py
before running the CLI/module interface, as the gold fix that must
score reward 1 against the hidden verifier suite.
"""
import numpy as np


class InstanceError(ValueError):
    """Raised when an input payload fails structural validation."""


def _validate_instance(instance):
    if "periods" not in instance or "capacity_per_period" not in instance or "items" not in instance:
        raise InstanceError("instance missing one of: periods, capacity_per_period, items")

    T = instance["periods"]
    if not isinstance(T, int) or T <= 0:
        raise InstanceError("periods must be a positive integer")

    capacity = instance["capacity_per_period"]
    if len(capacity) != T:
        raise InstanceError("capacity_per_period length must equal periods")
    for c in capacity:
        if c < 0:
            raise InstanceError("capacity_per_period entries must be non-negative")

    items = instance["items"]
    if not items:
        raise InstanceError("instance must contain at least one item")

    required_keys = {
        "id", "holding_cost", "setup_cost", "production_time",
        "setup_time", "initial_inventory", "demand",
    }
    for item in items:
        missing = required_keys - set(item)
        if missing:
            raise InstanceError(f"item {item.get('id', '?')} missing keys: {missing}")
        if len(item["demand"]) != T:
            raise InstanceError(f"item {item['id']}: demand length must equal periods")
        for field in ("holding_cost", "setup_cost", "production_time", "setup_time"):
            if item[field] < 0:
                raise InstanceError(f"item {item['id']}: {field} must be non-negative")
        if item["initial_inventory"] < 0:
            raise InstanceError(f"item {item['id']}: initial_inventory must be non-negative")
        for d in item["demand"]:
            if d < 0:
                raise InstanceError(f"item {item['id']}: demand entries must be non-negative")

    ids = [item["id"] for item in items]
    if len(set(ids)) != len(ids):
        raise InstanceError("item ids must be unique")


class VariableLayout:
    """Flat index map for the decision-variable vector.

    Order: production x[i,t] (t=0..T-1), setup indicator y[i,t]
    (t=0..T-1), new-changeover indicator c[i,t] (t=0..T-1), inventory
    level s[i,k] (k=0..T, where k=0 is the inventory position
    immediately before period 1).
    """

    def __init__(self, instance):
        self.I = len(instance["items"])
        self.T = int(instance["periods"])
        self._n_x = self.I * self.T
        self._n_y = self.I * self.T
        self._n_c = self.I * self.T
        self._n_s = self.I * (self.T + 1)
        self.n = self._n_x + self._n_y + self._n_c + self._n_s

    def x(self, i, t):
        return i * self.T + t

    def y(self, i, t):
        return self._n_x + i * self.T + t

    def c(self, i, t):
        return self._n_x + self._n_y + i * self.T + t

    def s(self, i, k):
        return self._n_x + self._n_y + self._n_c + i * (self.T + 1) + k


def _remaining_net_demand_bound(instance, layout, i, t):
    demand = instance["items"][i]["demand"]
    return float(sum(demand[t:]))


def _objective_vector(instance, layout):
    c = np.zeros(layout.n)
    for i, item in enumerate(instance["items"]):
        for t in range(layout.T):
            c[layout.y(i, t)] = item["setup_cost"]
        for k in range(1, layout.T + 1):
            c[layout.s(i, k)] = item["holding_cost"]
    return c


def _inventory_balance_rows(instance, layout):
    """One equality row per (item, period) tying production and
    inventory carry to demand, PLUS one equality row per item pinning
    the starting-inventory variable s[i,0] to the instance's given
    initial_inventory (the correction for defect #2 -- without this
    row s[i,0] is a free variable and the solver can manufacture stock
    that was never on hand)."""
    rows, rhs = [], []
    for i, item in enumerate(instance["items"]):
        demand = item["demand"]
        for k in range(1, layout.T + 1):
            row = np.zeros(layout.n)
            row[layout.s(i, k - 1)] = 1.0
            row[layout.x(i, k - 1)] = 1.0
            row[layout.s(i, k)] = -1.0
            rows.append(row)
            rhs.append(float(demand[k - 1]))

    for i, item in enumerate(instance["items"]):
        row = np.zeros(layout.n)
        row[layout.s(i, 0)] = 1.0
        rows.append(row)
        rhs.append(float(item["initial_inventory"]))

    return rows, rhs


def _changeover_rows(instance, layout):
    """One inequality row per (item, period) linking the new-changeover
    indicator c[i,t] to the setup indicator y[i,t]: c[i,t] >= y[i,t] -
    y[i,t-1] (y[i,-1] taken as 0 -- nothing was running before the
    horizon starts). Written as -c + y[i,t] - y[i,t-1] <= 0. Because
    c[i,t] only ever costs capacity and never helps the objective, the
    solver drives it down to exactly max(0, y[i,t]-y[i,t-1]) -- the
    correction for defect #1's real content: a genuine new changeover
    at t, or a free carryover when the same item ran in t-1 too."""
    rows, rhs = [], []
    for i in range(layout.I):
        for t in range(layout.T):
            row = np.zeros(layout.n)
            row[layout.c(i, t)] = -1.0
            row[layout.y(i, t)] = 1.0
            if t > 0:
                row[layout.y(i, t - 1)] = -1.0
            rows.append(row)
            rhs.append(0.0)
    return rows, rhs


def _production_capacity_rows(instance, layout):
    """One inequality row per period limiting total capacity draw --
    production time for everything made that period, plus setup/
    changeover time only for items undergoing a genuinely new
    changeover that period (c[i,t]), not for every period an item
    happens to be produced."""
    rows, rhs = [], []
    capacity = instance["capacity_per_period"]
    for t in range(layout.T):
        row = np.zeros(layout.n)
        for i, item in enumerate(instance["items"]):
            row[layout.x(i, t)] = item["production_time"]
            row[layout.c(i, t)] = item["setup_time"]
        rows.append(row)
        rhs.append(float(capacity[t]))
    return rows, rhs


def _setup_linking_rows(instance, layout):
    rows, rhs = [], []
    for i in range(layout.I):
        for t in range(layout.T):
            row = np.zeros(layout.n)
            row[layout.x(i, t)] = 1.0
            row[layout.y(i, t)] = -_remaining_net_demand_bound(instance, layout, i, t)
            rows.append(row)
            rhs.append(0.0)
    return rows, rhs


def _bounds_and_integrality(layout):
    lb = np.zeros(layout.n)
    ub = np.full(layout.n, np.inf)
    integrality = np.zeros(layout.n)
    for i in range(layout.I):
        for t in range(layout.T):
            ub[layout.y(i, t)] = 1.0
            integrality[layout.y(i, t)] = 1.0
    bounds = np.stack([lb, ub], axis=1)
    return bounds, integrality


def build_problem(instance):
    _validate_instance(instance)
    layout = VariableLayout(instance)

    c = _objective_vector(instance, layout)

    eq_rows, eq_rhs = _inventory_balance_rows(instance, layout)

    ub_rows, ub_rhs = _production_capacity_rows(instance, layout)
    link_rows, link_rhs = _setup_linking_rows(instance, layout)
    changeover_rows, changeover_rhs = _changeover_rows(instance, layout)
    ub_rows += link_rows + changeover_rows
    ub_rhs += link_rhs + changeover_rhs

    A_eq = np.array(eq_rows) if eq_rows else np.zeros((0, layout.n))
    b_eq = np.array(eq_rhs)
    A_ub = np.array(ub_rows) if ub_rows else np.zeros((0, layout.n))
    b_ub = np.array(ub_rhs)

    bounds, integrality = _bounds_and_integrality(layout)

    layout_dict = {
        "I": layout.I, "T": layout.T,
        "x_idx": layout.x, "y_idx": layout.y, "c_idx": layout.c, "s_idx": layout.s,
        "n": layout.n,
    }
    return c, A_ub, b_ub, A_eq, b_eq, bounds, integrality, layout_dict
