import time
from functions import names_col, recipes_col, price_col, _get_nested
from workers_manager import _authenticate

MIN_CYCLE_TIME = 1.0  # seconds

# Default timers (in seconds) when the player runs a task manually (0 workers)
DEFAULT_TIMERS = {
    "stockers": 30.0,
    "crafters": 60.0,
    "deliverers": 45.0,
}


# =====================================================================
# STOCKERS (Buying Raw Materials)
# =====================================================================

def start_stocker_task(
    username: str,
    item_path: str,
    qty_per_cycle: int = 1,
    base_time: float | None = None,
) -> dict:
    """Starts buying `item_path` (manual if 0 stockers, automated if 1+ stockers)."""
    if not isinstance(qty_per_cycle, int) or qty_per_cycle < 1:
        return {"result": "Quantity per cycle must be at least 1."}

    buy_prices = price_col.find_one({"_id": "buyprices"}) or {}
    unit_price = _get_nested(buy_prices, item_path, None)
    if unit_price is None or isinstance(unit_price, dict):
        return {"result": f"Raw material '{item_path}' does not exist in buyprices."}

    timer = float(base_time) if base_time is not None else DEFAULT_TIMERS["stockers"]

    names_col.update_one(
        {"_id": username},
        {
            "$set": {
                "tasks.stockers": {
                    "target": item_path,
                    "qty_per_cycle": qty_per_cycle,
                    "base_time": timer,
                    "last_tick": time.time(),
                    "active": True,
                }
            }
        },
    )
    return {"result": "Success"}


def sync_stocker_task(username: str, money_field: str = "money") -> dict:
    """
    Syncs stocker progress:
    - 0 stockers: completes 1 manual buy after `base_time`, then stops.
    - 1+ stockers: completes all elapsed buy cycles automatically at `base_time / workers`.
    """
    user = names_col.find_one({"_id": username})
    if not user:
        return {"result": "User profile not found."}

    task = user.get("tasks", {}).get("stockers")
    workers = user.get("workers", {}).get("stockers", 0)

    if not task or not task.get("target") or not task.get("active", False):
        return {"result": {"active": False, "bought": 0}}

    now = time.time()
    item_path = task["target"]
    qty_per_cycle = int(task.get("qty_per_cycle", 1))
    base_time = float(task.get("base_time", DEFAULT_TIMERS["stockers"]))
    last_tick = float(task.get("last_tick", now))
    is_manual = workers < 1

    cycle_time = base_time if is_manual else max(MIN_CYCLE_TIME, base_time / workers)
    elapsed = now - last_tick
    cycles_due = (1 if elapsed >= cycle_time else 0) if is_manual else int(elapsed // cycle_time)

    if cycles_due < 1:
        return {
            "result": {
                "active": True,
                "mode": "manual" if is_manual else "auto",
                "target": item_path,
                "bought": 0,
                "cycle_time": round(cycle_time, 2),
                "seconds_remaining": round(cycle_time - elapsed, 2),
            }
        }

    buy_prices = price_col.find_one({"_id": "buyprices"}) or {}
    unit_price = _get_nested(buy_prices, item_path, None)
    if unit_price is None or isinstance(unit_price, dict):
        return {"result": f"Raw material '{item_path}' no longer exists in buyprices."}

    cycle_cost = unit_price * qty_per_cycle

    # Cap cycles by available money
    max_cycles = cycles_due
    if cycle_cost > 0:
        max_cycles = min(max_cycles, int(user.get(money_field, 0) // cycle_cost))

    if max_cycles < 1:
        update_fields = {"tasks.stockers.last_tick": now}
        if is_manual:
            update_fields["tasks.stockers.active"] = False
        names_col.update_one({"_id": username}, {"$set": update_fields})
        return {
            "result": {
                "active": not is_manual,
                "mode": "manual" if is_manual else "auto",
                "target": item_path,
                "bought": 0,
                "status": "Stopped (not enough money)",
                "cycle_time": round(cycle_time, 2),
                "seconds_remaining": 0 if is_manual else round(cycle_time, 2),
            }
        }

    total_bought = max_cycles * qty_per_cycle
    total_cost = max_cycles * cycle_cost
    new_last_tick = now if is_manual else last_tick + (cycles_due * cycle_time)

    # Atomic update: deduct money, add raw material, advance last_tick
    query = {"_id": username, "tasks.stockers.last_tick": last_tick}
    inc_ops = {item_path: total_bought}
    set_ops = {"tasks.stockers.last_tick": new_last_tick}

    if is_manual:
        set_ops["tasks.stockers.active"] = False

    if total_cost > 0:
        query[money_field] = {"$gte": total_cost}
        inc_ops[money_field] = -total_cost

    res = names_col.update_one(query, {"$inc": inc_ops, "$set": set_ops})

    bought_count = total_bought if res.modified_count == 1 else 0
    remaining = 0.0 if is_manual else max(0.0, cycle_time - (now - new_last_tick))

    return {
        "result": {
            "active": not is_manual,
            "mode": "manual" if is_manual else "auto",
            "target": item_path,
            "bought": bought_count,
            "total_cost": total_cost if bought_count else 0,
            "cycle_time": round(cycle_time, 2),
            "seconds_remaining": round(remaining, 2),
        }
    }


# =====================================================================
# CRAFTERS (Crafting Recipes)
# =====================================================================

def start_crafter_task(
    username: str,
    product_name: str,
    base_time: float | None = None,
) -> dict:
    """Starts crafting `product_name` (manual if 0 crafters, automated if 1+ crafters)."""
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
    - 0 crafters: completes 1 manual craft after `base_time`, then stops.
    - 1+ crafters: completes all elapsed cycles automatically at `base_time / workers`.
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

    cycle_time = base_time if is_manual else max(MIN_CYCLE_TIME, base_time / workers)
    elapsed = now - last_tick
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

    recipe = recipes_col.find_one({"_id": product_name})
    if not recipe:
        return {"result": f"Recipe '{product_name}' no longer exists."}

    craft_prices = price_col.find_one({"_id": "craftingprices"}) or {}
    unit_fee = craft_prices.get(product_name, 0)

    # Cap cycles_due by what the player can afford (money + ingredients)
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

    # Atomic update: deduct ingredients + fee, add crafted products, advance last_tick
    query = {"_id": username, "tasks.crafters.last_tick": last_tick}
    inc_ops = {f"recipes.{product_name}": max_craftable}
    set_ops = {"tasks.crafters.last_tick": new_last_tick}

    if is_manual:
        set_ops["tasks.crafters.active"] = False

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


# =====================================================================
# DELIVERERS (Selling Raw Materials & Crafted Recipes)
# =====================================================================

def _get_sell_price(item_name: str, item_type: str):
    """
    Fetches live sell price from the Price collection:
    - 'raw'    -> Price._id = 'sellprices' (supports nested paths like 'steel.type1')
    - 'recipe' -> Price._id = 'recipesellprices' (falls back to 'sellprices')
    """
    if item_type == "recipe":
        recipe_prices = price_col.find_one({"_id": "recipesellprices"}) or {}
        if item_name in recipe_prices:
            return recipe_prices[item_name]
        fallback = price_col.find_one({"_id": "sellprices"}) or {}
        return fallback.get(item_name, None)

    sell_prices = price_col.find_one({"_id": "sellprices"}) or {}
    val = _get_nested(sell_prices, item_name, None)
    return None if isinstance(val, dict) else val


def start_deliverer_task(
    username: str,
    item_name: str,
    item_type: str = "raw",  # "raw" or "recipe"
    qty_per_cycle: int = 1,
    base_time: float | None = None,
) -> dict:
    """Starts selling `item_name` (manual if 0 deliverers, automated if 1+ deliverers)."""
    item_type = item_type.strip().lower()
    if item_type not in {"raw", "recipe"}:
        return {"result": "item_type must be 'raw' or 'recipe'."}
    if not isinstance(qty_per_cycle, int) or qty_per_cycle < 1:
        return {"result": "Quantity per cycle must be at least 1."}

    unit_price = _get_sell_price(item_name, item_type)
    if unit_price is None:
        return {"result": f"Sell price for '{item_name}' ({item_type}) not found."}

    inventory_path = f"recipes.{item_name}" if item_type == "recipe" else item_name
    timer = float(base_time) if base_time is not None else DEFAULT_TIMERS["deliverers"]

    names_col.update_one(
        {"_id": username},
        {
            "$set": {
                "tasks.deliverers": {
                    "target": item_name,
                    "item_type": item_type,
                    "inventory_path": inventory_path,
                    "qty_per_cycle": qty_per_cycle,
                    "base_time": timer,
                    "last_tick": time.time(),
                    "active": True,
                }
            }
        },
    )
    return {"result": "Success"}


def sync_deliverer_task(username: str, money_field: str = "money") -> dict:
    """
    Syncs deliverer progress:
    - 0 deliverers: completes 1 manual sale after `base_time`, then stops.
    - 1+ deliverers: completes all elapsed sale cycles automatically at `base_time / workers`.
    """
    user = names_col.find_one({"_id": username})
    if not user:
        return {"result": "User profile not found."}

    task = user.get("tasks", {}).get("deliverers")
    workers = user.get("workers", {}).get("deliverers", 0)

    if not task or not task.get("target") or not task.get("active", False):
        return {"result": {"active": False, "sold": 0}}

    now = time.time()
    item_name = task["target"]
    item_type = task.get("item_type", "raw")
    inventory_path = task.get(
        "inventory_path",
        f"recipes.{item_name}" if item_type == "recipe" else item_name,
    )
    qty_per_cycle = int(task.get("qty_per_cycle", 1))
    base_time = float(task.get("base_time", DEFAULT_TIMERS["deliverers"]))
    last_tick = float(task.get("last_tick", now))
    is_manual = workers < 1

    cycle_time = base_time if is_manual else max(MIN_CYCLE_TIME, base_time / workers)
    elapsed = now - last_tick
    cycles_due = (1 if elapsed >= cycle_time else 0) if is_manual else int(elapsed // cycle_time)

    if cycles_due < 1:
        return {
            "result": {
                "active": True,
                "mode": "manual" if is_manual else "auto",
                "target": item_name,
                "item_type": item_type,
                "sold": 0,
                "cycle_time": round(cycle_time, 2),
                "seconds_remaining": round(cycle_time - elapsed, 2),
            }
        }

    unit_price = _get_sell_price(item_name, item_type)
    if unit_price is None:
        return {"result": f"Sell price for '{item_name}' no longer exists."}

    # Cap cycles by available stock
    have = _get_nested(user, inventory_path, 0)
    max_cycles = min(cycles_due, int(have // qty_per_cycle))

    if max_cycles < 1:
        update_fields = {"tasks.deliverers.last_tick": now}
        if is_manual:
            update_fields["tasks.deliverers.active"] = False
        names_col.update_one({"_id": username}, {"$set": update_fields})
        return {
            "result": {
                "active": not is_manual,
                "mode": "manual" if is_manual else "auto",
                "target": item_name,
                "item_type": item_type,
                "sold": 0,
                "status": "Stopped (out of stock)",
                "cycle_time": round(cycle_time, 2),
                "seconds_remaining": 0 if is_manual else round(cycle_time, 2),
            }
        }

    total_sold = max_cycles * qty_per_cycle
    total_earned = total_sold * unit_price
    new_last_tick = now if is_manual else last_tick + (cycles_due * cycle_time)

    # Atomic update: deduct stock, add money, advance last_tick
    query = {
        "_id": username,
        "tasks.deliverers.last_tick": last_tick,
        inventory_path: {"$gte": total_sold},
    }
    inc_ops = {inventory_path: -total_sold, money_field: total_earned}
    set_ops = {"tasks.deliverers.last_tick": new_last_tick}

    if is_manual:
        set_ops["tasks.deliverers.active"] = False

    res = names_col.update_one(query, {"$inc": inc_ops, "$set": set_ops})

    sold_count = total_sold if res.modified_count == 1 else 0
    remaining = 0.0 if is_manual else max(0.0, cycle_time - (now - new_last_tick))

    return {
        "result": {
            "active": not is_manual,
            "mode": "manual" if is_manual else "auto",
            "target": item_name,
            "item_type": item_type,
            "sold": sold_count,
            "total_earned": total_earned if sold_count else 0,
            "cycle_time": round(cycle_time, 2),
            "seconds_remaining": round(remaining, 2),
        }
    }


# =====================================================================
# AUTHENTICATED WRAPPERS (For FastAPI Endpoints)
# =====================================================================

def start_stocker_task_auth(
    token: str,
    password: str,
    item_path: str,
    qty_per_cycle: int = 1,
    token_field: str = "token",
) -> dict:
    username, _, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}
    return start_stocker_task(username, item_path, qty_per_cycle)


def sync_stocker_task_auth(
    token: str,
    password: str,
    money_field: str = "money",
    token_field: str = "token",
) -> dict:
    username, _, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}
    return sync_stocker_task(username, money_field=money_field)


def start_crafter_task_auth(
    token: str,
    password: str,
    product_name: str,
    token_field: str = "token",
) -> dict:
    username, _, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}
    return start_crafter_task(username, product_name)


def sync_crafter_task_auth(
    token: str,
    password: str,
    money_field: str = "money",
    token_field: str = "token",
) -> dict:
    username, _, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}
    return sync_crafter_task(username, money_field=money_field)


def start_deliverer_task_auth(
    token: str,
    password: str,
    item_name: str,
    item_type: str = "raw",
    qty_per_cycle: int = 1,
    token_field: str = "token",
) -> dict:
    username, _, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}
    return start_deliverer_task(username, item_name, item_type, qty_per_cycle)


def sync_deliverer_task_auth(
    token: str,
    password: str,
    money_field: str = "money",
    token_field: str = "token",
) -> dict:
    username, _, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}
    return sync_deliverer_task(username, money_field=money_field)


def sync_all_tasks_auth(
    token: str,
    password: str,
    money_field: str = "money",
    token_field: str = "token",
) -> dict:
    """Syncs stockers, crafters, and deliverers in one call (useful on login)."""
    username, _, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}
    return {
        "result": {
            "stockers": sync_stocker_task(username, money_field=money_field)["result"],
            "crafters": sync_crafter_task(username, money_field=money_field)["result"],
            "deliverers": sync_deliverer_task(username, money_field=money_field)["result"],
        }
    }