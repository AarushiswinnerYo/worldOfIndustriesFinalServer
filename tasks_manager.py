import time
from functions import names_col, recipes_col, price_col, _get_nested

MIN_CYCLE_TIME = 1.0  # seconds

# Default timers (in seconds) when the player does the task manually (0 workers)
DEFAULT_TIMERS = {
    "stockers": 30.0,
    "crafters": 60.0,
    "deliverers": 45.0,
}


def start_crafter_task(username: str, product_name: str, base_time: float | None = None) -> dict:
    """Starts crafting `product_name` (manual if 0 workers, automated if 1+ workers)."""
    if not recipes_col.find_one({"_id": product_name}):
        return {"result": f"Recipe '{product_name}' does not exist."}

    timer = float(base_time) if base_time is not None else DEFAULT_TIMERS["crafters"]

    names_col.update_one(
        {"_id": username},
        {
            "$set": {
                "tasks.crafters": {
                    "target": product_name,
                    "base_time": timer,
                    "last_tick": time.time(),
                    "active": True,
                }
            }
        },
    )
    return {"result": "Success"}


def sync_crafter_task(username: str, money_field: str = "money") -> dict:
    """
    Syncs crafter progress:
    - 0 workers: completes 1 manual craft after `base_time`, then stops.
    - 1+ workers: completes all elapsed cycles automatically at `base_time / workers`.
    """
    user = names_col.find_one({"_id": username})
    if not user:
        return {"result": "User profile not found."}

    task = user.get("tasks", {}).get("crafters")
    workers = user.get("workers", {}).get("crafters", 0)

    if not task or not task.get("target") or not task.get("active", False):
        return {"result": {"active": False, "crafted": 0}}

    now = time.time()
    product_name = task["target"]
    base_time = float(task.get("base_time", DEFAULT_TIMERS["crafters"]))
    last_tick = float(task.get("last_tick", now))
    is_manual = workers < 1

    # Manual uses default base_time; workers divide it
    cycle_time = base_time if is_manual else max(MIN_CYCLE_TIME, base_time / workers)
    elapsed = now - last_tick

    # Manual mode only ever runs 1 cycle per start
    cycles_due = (1 if elapsed >= cycle_time else 0) if is_manual else int(elapsed // cycle_time)

    if cycles_due < 1:
        return {
            "result": {
                "active": True,
                "mode": "manual" if is_manual else "auto",
                "target": product_name,
                "crafted": 0,
                "cycle_time": round(cycle_time, 2),
                "seconds_remaining": round(cycle_time - elapsed, 2),
            }
        }

    # Fetch recipe & fee
    recipe = recipes_col.find_one({"_id": product_name})
    if not recipe:
        return {"result": f"Recipe '{product_name}' no longer exists."}

    craft_prices = price_col.find_one({"_id": "craftingprices"}) or {}
    unit_fee = craft_prices.get(product_name, 0)

    # Cap cycles_due by what the player can afford
    max_craftable = cycles_due
    if unit_fee > 0:
        max_craftable = min(max_craftable, int(user.get(money_field, 0) // unit_fee))

    for req in recipe.get("requirements", []):
        have = _get_nested(user, req["item"], 0)
        amt = int(req["amount"])
        if amt > 0:
            max_craftable = min(max_craftable, int(have // amt))

    if max_craftable < 1:
        update_fields = {"tasks.crafters.last_tick": now}
        if is_manual:
            update_fields["tasks.crafters.active"] = False
        names_col.update_one({"_id": username}, {"$set": update_fields})
        return {
            "result": {
                "active": not is_manual,
                "mode": "manual" if is_manual else "auto",
                "target": product_name,
                "crafted": 0,
                "status": "Stopped (missing materials or money)",
                "cycle_time": round(cycle_time, 2),
                "seconds_remaining": 0 if is_manual else round(cycle_time, 2),
            }
        }

    new_last_tick = now if is_manual else last_tick + (cycles_due * cycle_time)
    total_fee = unit_fee * max_craftable

    # Atomic update
    query = {"_id": username, "tasks.crafters.last_tick": last_tick}
    inc_ops = {f"recipes.{product_name}": max_craftable}
    set_ops = {"tasks.crafters.last_tick": new_last_tick}

    if is_manual:
        set_ops["tasks.crafters.active"] = False  # Stop after 1 manual craft

    if total_fee > 0:
        query[money_field] = {"$gte": total_fee}
        inc_ops[money_field] = -total_fee

    for req in recipe.get("requirements", []):
        path = req["item"]
        needed = int(req["amount"]) * max_craftable
        query[path] = {"$gte": needed}
        inc_ops[path] = inc_ops.get(path, 0) - needed

    res = names_col.update_one(query, {"$inc": inc_ops, "$set": set_ops})

    crafted_count = max_craftable if res.modified_count == 1 else 0
    remaining = 0.0 if is_manual else max(0.0, cycle_time - (now - new_last_tick))

    return {
        "result": {
            "active": not is_manual,
            "mode": "manual" if is_manual else "auto",
            "target": product_name,
            "crafted": crafted_count,
            "cycle_time": round(cycle_time, 2),
            "seconds_remaining": round(remaining, 2),
        }
    }