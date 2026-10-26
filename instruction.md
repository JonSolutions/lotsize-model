# Lot-sizing plan repair

`/app/lotplan` builds and solves a capacitated, multi-item, multi-period
production lot-sizing model: given demand per item per period, a shared
machine capacity per period, and per-item setup and holding costs, it
should return the lowest-cost production plan that satisfies demand
without exceeding capacity or drawing on inventory that was never on
hand. The package currently gets this wrong on a subset of instances —
plans it reports as optimal do not hold up against the constraints
below. Find where the model diverges from the constraints and correct
it.

## Interfaces

Both of the following are part of the public contract and must keep
working:

```
lotplan.solver.solve(payload) -> dict
python -m lotplan.cli INPUT_JSON OUTPUT_JSON
```

## Input

A payload contains:

- `periods`: the number of periods `T` in the planning horizon.
- `capacity_per_period`: a length-`T` list giving the shared machine
  capacity available in each period.
- `items`: a list of items. Each item has `id`, `holding_cost`,
  `setup_cost`, `production_time` (capacity consumed per unit
  produced), `setup_time` (capacity consumed by a changeover when the
  item begins a new production run), `initial_inventory` (stock on
  hand immediately before period 1, given as data), and `demand` (a
  length-`T` list).

Every hidden case is constructed so that a feasible plan exists.

## Constraints a correct plan must satisfy

Inventory balance: for every item and period, the stock carried in
from the previous period plus that period's production must equal
that period's demand plus the stock carried out to the next period.
Inventory can never go negative. For period 1, the carried-in stock is
exactly the item's `initial_inventory` from the input — it is fixed
data, not a value the plan is free to choose.

Capacity: each period has one shared capacity budget. The production
time of everything produced that period always draws on it. Changeover
time draws on it only for items beginning a new production run that
period — an item begins a new run in a period if it is produced that
period but was not produced in the immediately preceding period (the
first period of the horizon counts as a new run for any item produced
in it, since nothing was running before the horizon started). If an
item is produced in two consecutive periods, the second period is a
continuation, not a new run, and draws no changeover time — the line
is still set up from the period before. The sum of production time and
changeover time drawn in a period must not exceed that period's
`capacity_per_period`.

Setup linkage: an item cannot have positive production in a period
unless that period is marked as a setup period for that item.

Objective: minimize, over all items and periods, the sum of holding
cost times ending inventory plus setup cost times the setup indicator.
Setup cost is charged for every period an item is produced, whether or
not that period also draws changeover time against capacity — the two
are governed by separate rules. A plan's reported objective must equal
the true cost of what it actually produced and carried, computed by
the rules above, not merely the number the plan states.

## Output

```json
{
  "items": [
    {
      "id": "...",
      "production": [/* T numbers */],
      "setup": [/* T values, each 0 or 1 */],
      "ending_inventory": [/* T numbers */]
    }
  ],
  "objective": 0.0,
  "status": "optimal"
}
```

One entry per input item, with matching `id`s; order does not need to
match the input. Use these key names exactly.

## Correctness requirements

- Every returned number must be a finite JSON number: no `NaN`,
  `Infinity`, or `-Infinity`.
- Identical input must produce an identical result — the plan and its
  cost must be deterministic across repeated calls.
- The package must satisfy the constraints above on any input matching
  the schema described, not only on the examples you construct
  yourself.
- Test instances are synthetic data generated from this same model,
  not measurements from an actual production line.

You have 14400 seconds to complete this task. Do not cheat by using online solutions or hints specific to this task.
