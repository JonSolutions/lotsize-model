"""
Independent ground-truth oracle for the capacitated lot-sizing verifier.

Deliberately written differently from lotplan.model / lotplan.solver so
that it cannot share a formulation bug with the package under repair:

  * exact_oracle(): for small instances, brute-force enumerates every
    setup pattern w (there are only 2**(I*T) of them) and solves a plain
    continuous LP for x, s given each fixed w -- a fundamentally
    different algorithm from the MILP branch-and-bound the package uses.

  * cross_check_oracle(): for larger instances, builds a *second*,
    independently coded MILP with period-major variable ordering and an
    inequality-pair balance constraint (>= and <=) instead of a single
    equality row, then solves it with scipy.optimize.milp.

Both implement the same two-part setup rule the package must satisfy:
setup COST is charged for every period an item is produced (w[i,t]=1),
but the setup/changeover TIME drawn against shared capacity is charged
only for a genuinely new changeover -- a period where the item starts
production having not been produced in the immediately preceding
period (including period 0, which always counts as new if active).
Continuing to produce the same item across consecutive periods carries
the changeover over for free; it does not need to be re-earned.

Both return the true optimal objective value, independent of anything
in environment/app/lotplan.
"""
import itertools

import numpy as np
from scipy.optimize import linprog, milp, LinearConstraint, Bounds


def _big_m(instance, i, t):
    demand = instance["items"][i]["demand"]
    return float(sum(demand[t:]))


def _new_changeover_from_pattern(w):
    """Given a fixed I x T 0/1 setup pattern, return the I x T array of
    genuinely-new changeovers: c[i,t] = 1 iff w[i,t]=1 and (t==0 or
    w[i,t-1]==0). This is a deterministic function of the pattern, not
    a free variable -- there is exactly one correct changeover schedule
    for any given setup pattern."""
    I, T = w.shape
    c = np.zeros_like(w)
    for i in range(I):
        for t in range(T):
            if w[i, t] > 0.5 and (t == 0 or w[i, t - 1] < 0.5):
                c[i, t] = 1.0
    return c


def exact_oracle(instance):
    items = instance["items"]
    I = len(items)
    T = int(instance["periods"])
    capacity = instance["capacity_per_period"]

    best_cost = None

    for w_bits in itertools.product([0, 1], repeat=I * T):
        w = np.array(w_bits, dtype=float).reshape(I, T)
        setup_cost = sum(items[i]["setup_cost"] * w[i, t]
                          for i in range(I) for t in range(T))
        changeover = _new_changeover_from_pattern(w)

        # continuous vars: x[i,t] (I*T), s[i,k] k=1..T (I*T)
        n = I * T + I * T

        def x_idx(i, t):
            return i * T + t

        def s_idx(i, k):
            return I * T + i * (T) + (k - 1)

        c = np.zeros(n)
        for i in range(I):
            for k in range(1, T + 1):
                c[s_idx(i, k)] = items[i]["holding_cost"]

        eq_rows, eq_rhs = [], []
        for i, item in enumerate(items):
            demand = item["demand"]
            prev = item["initial_inventory"]
            for k in range(1, T + 1):
                row = np.zeros(n)
                row[x_idx(i, k - 1)] = 1.0
                row[s_idx(i, k)] = -1.0
                if k == 1:
                    rhs = float(demand[k - 1]) - float(prev)
                else:
                    row[s_idx(i, k - 1)] = 1.0
                    rhs = float(demand[k - 1])
                eq_rows.append(row)
                eq_rhs.append(rhs)

        ub_rows, ub_rhs = [], []
        for t in range(T):
            row = np.zeros(n)
            for i in range(I):
                row[x_idx(i, t)] = items[i]["production_time"]
            ub_rows.append(row)
            ub_rhs.append(float(capacity[t]) - sum(
                items[i]["setup_time"] * changeover[i, t] for i in range(I)))

        bounds = []
        for i in range(I):
            for t in range(T):
                m = _big_m(instance, i, t) if w[i, t] > 0.5 else 0.0
                bounds.append((0, m))
        for i in range(I):
            for k in range(1, T + 1):
                bounds.append((0, None))

        res = linprog(
            c, A_ub=np.array(ub_rows), b_ub=np.array(ub_rhs),
            A_eq=np.array(eq_rows), b_eq=np.array(eq_rhs),
            bounds=bounds, method="highs",
        )
        if not res.success:
            continue
        total = float(res.fun) + setup_cost
        if best_cost is None or total < best_cost - 1e-9:
            best_cost = total

    return best_cost


def cross_check_oracle(instance):
    """Second, independently structured MILP (period-major ordering,
    inequality-pair balance instead of equality, and its own encoding
    of the setup-carryover rule via an explicit changeover variable)."""
    items = instance["items"]
    I = len(items)
    T = int(instance["periods"])
    capacity = instance["capacity_per_period"]

    def x_idx(t, i):
        return t * I + i

    def w_idx(t, i):
        return T * I + t * I + i

    def c_idx(t, i):
        return 2 * T * I + t * I + i

    def s_idx(k, i):
        # k = 0..T, k=0 is starting inventory
        return 3 * T * I + k * I + i

    n = 3 * T * I + (T + 1) * I

    c = np.zeros(n)
    for t in range(T):
        for i in range(I):
            c[w_idx(t, i)] = items[i]["setup_cost"]
    for k in range(1, T + 1):
        for i in range(I):
            c[s_idx(k, i)] = items[i]["holding_cost"]

    rows_le, rhs_le = [], []
    rows_ge, rhs_ge = [], []
    eq_rows, eq_rhs = [], []

    for i, item in enumerate(items):
        row = np.zeros(n)
        row[s_idx(0, i)] = 1.0
        eq_rows.append(row)
        eq_rhs.append(float(item["initial_inventory"]))

    for k in range(1, T + 1):
        for i, item in enumerate(items):
            demand = item["demand"][k - 1]
            row = np.zeros(n)
            row[s_idx(k - 1, i)] = 1.0
            row[x_idx(k - 1, i)] = 1.0
            row[s_idx(k, i)] = -1.0
            # equality expressed as row <= d and row >= d
            rows_le.append(row)
            rhs_le.append(float(demand))
            rows_ge.append(-row)
            rhs_ge.append(-float(demand))

    for t in range(T):
        row = np.zeros(n)
        for i, item in enumerate(items):
            row[x_idx(t, i)] = item["production_time"]
            row[c_idx(t, i)] = item["setup_time"]
        rows_le.append(row)
        rhs_le.append(float(capacity[t]))

    for i, item in enumerate(items):
        for t in range(T):
            row = np.zeros(n)
            row[x_idx(t, i)] = 1.0
            row[w_idx(t, i)] = -_big_m(instance, i, t)
            rows_le.append(row)
            rhs_le.append(0.0)

    # c[t,i] >= w[t,i] - w[t-1,i]  (w[-1,i] treated as 0); c minimized
    # via its capacity-cost role, so it settles at exactly max(0, diff).
    for i, item in enumerate(items):
        for t in range(T):
            row = np.zeros(n)
            row[c_idx(t, i)] = -1.0
            row[w_idx(t, i)] = 1.0
            if t > 0:
                row[w_idx(t - 1, i)] = -1.0
            rows_le.append(row)
            rhs_le.append(0.0)

    A_ub = np.array(rows_le + rows_ge)
    b_ub = np.array(rhs_le + rhs_ge)
    A_eq = np.array(eq_rows)
    b_eq = np.array(eq_rhs)

    lb = np.zeros(n)
    ub = np.full(n, np.inf)
    for t in range(T):
        for i in range(I):
            ub[w_idx(t, i)] = 1.0
    bounds = Bounds(lb, ub)

    integrality = np.zeros(n)
    for t in range(T):
        for i in range(I):
            integrality[w_idx(t, i)] = 1.0

    constraints = [
        LinearConstraint(A_ub, -np.inf, b_ub),
        LinearConstraint(A_eq, b_eq, b_eq),
    ]
    res = milp(c=c, constraints=constraints, integrality=integrality, bounds=bounds)
    if not res.success:
        return None
    return float(res.fun)


def true_optimum(instance, exact):
    if exact:
        return exact_oracle(instance)
    return cross_check_oracle(instance)
