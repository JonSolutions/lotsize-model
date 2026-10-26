"""
Deterministic instance generator for the capacitated lot-sizing verifier.

Every instance produced here is constructed to be feasible: the trivial
"produce exactly this period's demand, every period, for every item with
positive demand" plan always fits within the generated capacity, so a
feasible (and usually much cheaper) plan always exists. Capacity is not
so generous that setups/inventory carrying become irrelevant -- there is
real tension between paying a setup cost every period vs. batching
production and paying holding cost instead.
"""
import random


def generate_instance(seed, n_items, n_periods):
    rng = random.Random(seed)
    items = []
    for i in range(n_items):
        demand = [rng.randint(0, 18) for _ in range(n_periods)]
        # keep at least one period of positive demand
        if sum(demand) == 0:
            demand[0] = rng.randint(1, 18)
        items.append({
            "id": f"item-{i}",
            "holding_cost": round(rng.uniform(0.5, 3.0), 2),
            "setup_cost": round(rng.uniform(20.0, 80.0), 2),
            "production_time": round(rng.uniform(1.0, 3.0), 2),
            "setup_time": round(rng.uniform(3.0, 10.0), 2),
            "initial_inventory": rng.choice([0, 0, 0, rng.randint(1, 10)]),
            "demand": demand,
        })

    capacity = []
    for t in range(n_periods):
        worst_case = sum(it["production_time"] * it["demand"][t] for it in items)
        worst_case += sum(it["setup_time"] for it in items if it["demand"][t] > 0)
        # generous headroom so the trivial per-period plan always fits,
        # while still leaving batching/setup trade-offs meaningful
        capacity.append(round(worst_case * 1.6 + 5.0, 2))

    return {
        "periods": n_periods,
        "capacity_per_period": capacity,
        "items": items,
    }


# Hidden instance suite. Sizes kept small enough that the small ones are
# tractable for exact brute-force cross-validation (I*T <= 12 binary
# setup variables) and the larger ones stay well within scipy.optimize
# .milp's practical range for CI-length runtimes.
HIDDEN_SUITE = [
    {"name": "tiny-1", "seed": 101, "n_items": 2, "n_periods": 3, "exact": True},
    {"name": "tiny-2", "seed": 202, "n_items": 2, "n_periods": 4, "exact": True},
    {"name": "small-1", "seed": 303, "n_items": 3, "n_periods": 4, "exact": True},
    {"name": "small-2", "seed": 404, "n_items": 3, "n_periods": 5, "exact": False},
    {"name": "medium-1", "seed": 505, "n_items": 4, "n_periods": 6, "exact": False},
    {"name": "medium-2", "seed": 606, "n_items": 5, "n_periods": 6, "exact": False},
    {"name": "wide-1", "seed": 707, "n_items": 6, "n_periods": 5, "exact": False},
    {"name": "long-1", "seed": 808, "n_items": 3, "n_periods": 8, "exact": False},
]


# Hand-crafted instances (not randomly generated) whose capacity is
# deliberately tight enough that the true-optimal plan requires a
# single item to run in two immediately consecutive periods. A package
# that charges changeover time on every producing period, rather than
# only on a genuinely new production run, has a strictly smaller
# feasible region here than reality allows -- these instances catch a
# fix that patches the missing setup-time term naively (by copying it
# from the setup-cost side, which is charged every producing period)
# without implementing the carryover rule the instruction states.
HAND_CRAFTED = [
    ("carryover-1", {
        "periods": 3,
        "capacity_per_period": [0, 20, 12],
        "items": [
            {"id": "item-0", "holding_cost": 3.0, "setup_cost": 1.0,
             "production_time": 1.0, "setup_time": 8.0,
             "initial_inventory": 0, "demand": [0, 12, 12]},
        ],
    }, True),
    ("carryover-2", {
        "periods": 3,
        "capacity_per_period": [5, 23, 15],
        "items": [
            {"id": "item-A", "holding_cost": 3.0, "setup_cost": 1.0,
             "production_time": 1.0, "setup_time": 8.0,
             "initial_inventory": 0, "demand": [0, 12, 12]},
            {"id": "item-B", "holding_cost": 1.0, "setup_cost": 1.0,
             "production_time": 1.0, "setup_time": 2.0,
             "initial_inventory": 0, "demand": [3, 3, 3]},
        ],
    }, True),
]


def hidden_instances():
    for spec in HIDDEN_SUITE:
        inst = generate_instance(spec["seed"], spec["n_items"], spec["n_periods"])
        yield spec["name"], inst, spec["exact"]
    for name, inst, exact in HAND_CRAFTED:
        yield name, inst, exact
