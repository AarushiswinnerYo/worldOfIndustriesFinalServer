import os
from pymongo import MongoClient
from werkzeug.security import check_password_hash

MONGO_URI = os.getenv("MDB_CLUST")
client = MongoClient(MONGO_URI)

db = client["Users"]  # Match your exact database name

names_col = db["names"]
login_tokens_col = db["loginTokens"]

VALID_CATEGORIES = {"stockers", "crafters", "deliverers"}

price_col = db["Price"]
DEFAULT_WORKER_COST = 500


def get_worker_cost() -> int:
    doc = price_col.find_one({"_id": "workerprice"}) or {}
    return int(doc.get("price", DEFAULT_WORKER_COST))


def hire_workers(
    token: str,
    password: str,
    count: int = 1,
    money_field: str = "money",
    token_field: str = "token",
) -> dict:
    """Atomically deducts money (using live MongoDB price) and adds `count` workers to `workers.idle`."""
    if not isinstance(count, int) or count < 1:
        return {"result": "Count must be at least 1."}

    username, _, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}

    worker_cost = get_worker_cost()
    total_cost = worker_cost * count

    result = names_col.update_one(
        {"_id": username, money_field: {"$gte": total_cost}},
        {"$inc": {money_field: -total_cost, "workers.idle": count}},
    )

    if result.modified_count == 1:
        return {"result": "Success"}

    user = names_col.find_one({"_id": username}, {money_field: 1}) or {}
    have = user.get(money_field, 0)
    return {"result": f"Not enough money. Need {total_cost}, have {have}."}
def _verify_password(stored_pw: str, provided_pw: str) -> bool:
    if not stored_pw:
        return False
    if stored_pw.startswith(("pbkdf2:", "scrypt:")):
        return check_password_hash(stored_pw, provided_pw)
    return stored_pw == provided_pw


def _authenticate(token: str, password: str, token_field: str = "token"):
    token_doc = login_tokens_col.find_one({token_field: token})
    if not token_doc:
        return None, None, "Invalid token."

    username = token_doc["_id"]
    user = names_col.find_one({"_id": username})
    if not user:
        return None, None, "User profile not found."

    stored_pw = user.get(username)
    if not _verify_password(str(stored_pw or ""), password):
        return None, None, "Invalid password."

    return username, user, None


def allot_workers(
    token: str,
    password: str,
    category: str,
    count: int,
    token_field: str = "token",
) -> dict:
    """Moves `count` workers from idle into `category`."""
    category = category.strip().lower()
    if category not in VALID_CATEGORIES:
        return {"result": f"Invalid category. Choose from: {', '.join(sorted(VALID_CATEGORIES))}."}
    if not isinstance(count, int) or count < 1:
        return {"result": "Count must be at least 1."}

    username, _, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}

    # Atomic check & transfer: idle -> category
    result = names_col.update_one(
        {"_id": username, "workers.idle": {"$gte": count}},
        {"$inc": {"workers.idle": -count, f"workers.{category}": count}},
    )

    if result.modified_count == 1:
        return {"result": "Success"}

    user = names_col.find_one({"_id": username}, {"workers": 1}) or {}
    idle = user.get("workers", {}).get("idle", 0)
    return {"result": f"Not enough idle workers. Need {count}, have {idle}."}


def unassign_workers(
    token: str,
    password: str,
    category: str,
    count: int,
    token_field: str = "token",
) -> dict:
    """Moves `count` workers from `category` back to idle."""
    category = category.strip().lower()
    if category not in VALID_CATEGORIES:
        return {"result": f"Invalid category. Choose from: {', '.join(sorted(VALID_CATEGORIES))}."}
    if not isinstance(count, int) or count < 1:
        return {"result": "Count must be at least 1."}

    username, _, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}

    # Atomic check & transfer: category -> idle
    result = names_col.update_one(
        {"_id": username, f"workers.{category}": {"$gte": count}},
        {"$inc": {f"workers.{category}": -count, "workers.idle": count}},
    )

    if result.modified_count == 1:
        return {"result": "Success"}

    user = names_col.find_one({"_id": username}, {"workers": 1}) or {}
    assigned = user.get("workers", {}).get(category, 0)
    return {"result": f"Not enough workers in {category}. Need {count}, have {assigned}."}


def get_workers(token: str, password: str, token_field: str = "token") -> dict:
    """Returns the player's current worker breakdown."""
    _, user, err = _authenticate(token, password, token_field)
    if err:
        return {"result": err}

    workers = user.get("workers", {})
    if not isinstance(workers, dict):
        workers = {"idle": 0, "stockers": 0, "crafters": 0, "deliverers": 0}

    return {
        "result": {
            "idle": workers.get("idle", 0),
            "stockers": workers.get("stockers", 0),
            "crafters": workers.get("crafters", 0),
            "deliverers": workers.get("deliverers", 0),
        }
    }