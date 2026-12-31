from fastapi import FastAPI, Request
from pydantic import BaseModel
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
def buy_materials(token: str, amount: int, passwd: str, material_name:str, request: Request, material_subtype=""):
    return buyFunc(token=token, amount=amount, passwd=passwd, materialName=material_name,materialSubType=material_subtype)

@app.post("/sell")
def sell_materials(token: str, amount: int, passwd: str, material_name:str, request: Request, material_subtype=""):
    return sellFunc(token=token, amount=amount, passwd=passwd, materialName=material_name,materialSubType=material_subtype)

@app.post("/sellrec")
def sell_recipe(token: str, amount: int, passwd: str, material_name:str, request: Request, material_subtype=""):
    return sellRecipeFunc(token=token, amount=amount, passwd=passwd, materialName=material_name,materialSubType=material_subtype)

@app.post("/sellRecipePrices")
def get_recipe_selling_prices(request: Request):
    pricesSellRecipe=getRecipeSellPrices()
    return pricesSellRecipe

class CraftRequest(BaseModel):
    token: str
    password: str
    product_name: str
    qty: int = 1


@app.post("/craft")
def craft_endpoint(req: CraftRequest):
    return craft_item(
        token=req.token,
        password=req.password,
        product_name=req.product_name,
        qty=req.qty,
        money_field="money",
        token_field="token",
    )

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