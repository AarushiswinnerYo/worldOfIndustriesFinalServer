from fastapi import FastAPI, Request
from pydantic import BaseModel
from typing import Optional
from tokenGenerator import gen
from functions import *
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from workers_manager import (
    allot_workers,
    unassign_workers,
    get_workers,
    hire_workers,
    get_worker_cost,
)
from tasks_manager import (
    start_stocker_task_auth,
    sync_stocker_task_auth,
    start_crafter_task_auth,
    sync_crafter_task_auth,
    start_deliverer_task_auth,
    sync_deliverer_task_auth,
)


class BuyStartRequest(BaseModel):
    token: str
    password: str
    material_name: str      # e.g. "wood" or "steel.type1"
    material_subtype: Optional[str]= None
    qty_per_cycle: int = 1
    @property  # Use @computed_field instead if you need it in .model_dump()
    def item_path(self) -> str:
        if self.material_subtype:
            return f"{self.material_name}.{self.material_subtype}"
        return self.material_name

class SellStartRequest(BaseModel):
    token: str
    password: str
    material_name: str      # e.g. "wood" or "steel.type1"
    material_subtype: Optional[str]=None
    qty_per_cycle: int = 1
    @property  # Use @computed_field instead if you need it in .model_dump()
    def item_name(self) -> str:
        if self.material_subtype:
            return f"{self.material_name}.{self.material_subtype}"
        return self.material_name


class CraftStartRequest(BaseModel):
    token: str
    password: str
    product_name: str       # e.g. "Wooden Planks"


class SyncRequest(BaseModel):
    token: str
    password: str


class SyncRequest(BaseModel):
    token: str
    password: str

app = FastAPI()
limiter = Limiter(key_func=get_remote_address, default_limits=["1000/hour"])
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
class Item(BaseModel):
    name: str
    price: float
    is_offer: bool | None = None

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

@app.get("/")
@limiter.limit("60/minute")
def read_root(request: Request):
    return {"Hello": "World"}

app.mount("/.well-known", StaticFiles(directory=".well-known"), name="well-known")

@app.post("/signup")
def signup_user(username: str, passwd: str, request: Request):
    signRes=signUp(username, passwd)
    return {"result": signRes}

@app.post("/login")
def login_user(username: str, passwd: str, request: Request):
    loginRes=login(username, passwd)
    if loginRes=="correct!":
        loginT=loginToken(username)
        return {"result": loginRes, "token":loginT}
    else:
        return {"result": loginRes}

@app.post("/loginToken")
def get_login_token(token: str, request: Request):
    lt=tokenLogin(token)
    return {"user":lt}


class WorkerActionRequest(BaseModel):
    token: str
    password: str
    category: str  # "stockers", "crafters", or "deliverers"
    count: int


class WorkerStatusRequest(BaseModel):
    token: str
    password: str


@app.post("/workers/allot")
def allot_workers_endpoint(req: WorkerActionRequest, request: Request):
    return allot_workers(
        token=req.token,
        password=req.password,
        category=req.category,
        count=req.count,
    )


@app.post("/workers/unassign")
def unassign_workers_endpoint(req: WorkerActionRequest, request: Request):
    return unassign_workers(
        token=req.token,
        password=req.password,
        category=req.category,
        count=req.count,
    )


@app.post("/workers/status")
def worker_status_endpoint(req: WorkerStatusRequest, request: Request):
    return get_workers(token=req.token, password=req.password)

class HireWorkersRequest(BaseModel):
    token: str
    password: str
    count: int = 1


# Fetch current worker hire price from MongoDB
@app.get("/workers/price")
def worker_price_endpoint():
    return {"result": get_worker_cost()}


# Hire workers using the live MongoDB price
@app.post("/workers/hire")
def hire_workers_endpoint(req: HireWorkersRequest):
    return hire_workers(
        token=req.token,
        password=req.password,
        count=req.count,
        money_field="money",
    )

@app.post("/buyPrices")
def get_buy_prices(request: Request):
    prices=getBuyPrices()
    return prices

@app.post("/craftPrices")
def get_craft_prices(request: Request):
    pricesCraft=getCraftPrices()
    return pricesCraft

@app.post("/buy")
def buy_start_endpoint(req: BuyStartRequest, request: Request):
    return start_stocker_task_auth(
        token=req.token,
        password=req.password,
        item_path=req.item_path,
        qty_per_cycle=req.qty_per_cycle,
    )


@app.post("/buy/sync")
def buy_sync_endpoint(req: SyncRequest, request: Request):
    return sync_stocker_task_auth(
        token=req.token,
        password=req.password,
        money_field="money",
    )


@app.post("/sell")
def sell_start_endpoint(req: SellStartRequest):
    return start_deliverer_task_auth(
        token=req.token,
        password=req.password,
        item_name=req.item_name,
        item_type=req.item_type,
        qty_per_cycle=req.qty_per_cycle,
    )


@app.post("/sell/sync")
def sell_sync_endpoint(req: SyncRequest):
    return sync_deliverer_task_auth(
        token=req.token,
        password=req.password,
        money_field="money",
    )


# --- Crafting (Crafters) ---
@app.post("/craft")
def craft_start_endpoint(req: CraftStartRequest):
    return start_crafter_task_auth(
        token=req.token,
        password=req.password,
        product_name=req.product_name,
    )


@app.post("/craft/sync")
def craft_sync_endpoint(req: SyncRequest):
    return sync_crafter_task_auth(
        token=req.token,
        password=req.password,
        money_field="money",
    )
@app.post("/sellRecipePrices")
def get_recipe_selling_prices(request: Request):
    pricesSellRecipe=getRecipeSellPrices()
    return pricesSellRecipe

@app.post("/sellPrices")
def get_sell_prices(request: Request):
    pricesSell=getSellPrices()
    return pricesSell

@app.get("/requirements/{product_name}")
def single_requirements_endpoint(product_name: str):
    return get_recipe_requirements(product_name)


# Get requirements for all recipes (GET /requirements)
@app.get("/requirements")
def all_requirements_endpoint():
    return get_all_requirements()

@app.post('/userInfo')
def get_User_Info(token: str, request: Request):
    info=showInv(token)
    return {"info":info}