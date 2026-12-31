import os
import ast
import pickle
import random
from pymongo import MongoClient
import tokenGenerator as tg
from werkzeug.security import check_password_hash, generate_password_hash

cluster=os.getenv("MDB_CLUST")
client=MongoClient(cluster)
songLikesDB=client.songLikes
songlikes=songLikesDB.likes
userIDs=songLikesDB.userIDs
db=client.Users
profs=db.names
tl=db.loginTokens
lists=db.listings
rawMaterialToRecipe=db.rawMaterialsToRecipes
price=db.Price
resources=["wood", "steel", "plants", "metal", "plastic"]
materials={"steel":["type1","type2","type3"], "plants":["cotton","wool","silk","bamboo","tomato","onion"],"metal":["iron", "tungsten","copper"], "wood":["wood"],"plastic":["plastic"]}
def signUp(user, passwd):
    j=profs.find_one({f"{user}": {'$exists': True}})
    if j==None:
        c={"_id":f"{user}",f"{user}":passwd,
           "wood":50,
           "steel":{"type1":0, "type2":0, "type3":0},
           "plants":{"cotton":0, "wool":0, "silk":0, "bamboo":0, "tomato":0, "onion":0},
           "metal":{"iron":0, "tungsten":0, "copper":0},
           "plastic":0,
           "money":10000,
           "recipes": {
    "tier 1": {
      "Wooden Planks": 0,
      "Wood Pulp": 0,
      "Paper": 0,
      "Bamboo Poles": 0,
      "Cotton Fabric": 0,
      "Woolen Yarn": 0,
      "Silk Cloth": 0,
      "Iron Nails": 0,
      "Iron Ingot": 0,
      "Copper Wire": 0,
      "Copper Coil": 0,
      "Plastic Casing": 0,
      "Plastic Pipes": 0,
      "Tungsten Filament": 0,
      "Steel Beam": 0,
      "Steel Sheet": 0,
      "High-Grade Alloy": 0,
      "Potato Chips": 0,
      "Tomato Sauce": 0,
      "Vegetable Stew": 0
    },
    "tier 2": {
      "Insulated Cable": 0,
      "Wooden Chair": 0,
      "Bamboo Table": 0,
      "Cotton T-Shirt": 0,
      "Winter Sweater": 0,
      "Luxury Dress": 0,
      "Notebook": 0,
      "Light Bulb": 0,
      "Kitchen Knife": 0,
      "Cooking Pot": 0,
      "Power Tool": 0,
      "Cardboard Box": 0,
      "Silk Bedding": 0,
      "Wool Blanket": 0,
      "Plumbing Kit": 0,
      "Metal Shelving": 0,
      "Electric Fan": 0,
      "Packaged Meal": 0,
      "Gourmet Pasta Sauce": 0,
      "Alloy Wrench": 0
    },
    "tier 3": {
      "Electric Motor": 0,
      "Reinforced Frame": 0,
      "Industrial Drill": 0,
      "Smart Appliance": 0,
      "Heavy Machinery": 0,
      "Dining Set": 0,
      "Designer Wardrobe": 0,
      "Office Desk Setup": 0,
      "Commercial Kitchen Kit": 0,
      "HVAC Unit": 0,
      "Portable Generator": 0,
      "Automated Conveyor": 0,
      "Luxury Bedroom Suite": 0,
      "Catering Food Pack": 0,
      "Industrial Water Pump": 0,
      "Workshop Toolset": 0,
      "High-Intensity Floodlight": 0,
      "Precision Lathe": 0,
      "Modular Prefab Cabin": 0,
      "Automated Factory Line": 0
    }
  },
           "group":"None"}
        profs.insert_one(c)
        return "Done!"
    else:
        return "User exists!"

def listListings(typeOfMaterial,material):
    material.lower()
    allLists=lists.find_one({"_id":"lists"})
    finalList=allLists[material][typeOfMaterial]
    print(finalList)
    return finalList

def verify_login(entered_user: str, entered_passwd: str) -> bool:
    user_doc = profs.find_one({"_id": entered_user})
    if not user_doc:
        return False

    stored = user_doc.get(entered_user, "")

    # Hashed password (Werkzeug hashes start with "scrypt:" or "pbkdf2:")
    if stored.startswith(("scrypt:", "pbkdf2:")):
        if stored == entered_passwd:
            # If the stored password is already a hash but matches the entered password, return True
            return True
        return check_password_hash(stored, entered_passwd)

    # Legacy plain-text password -> verify and upgrade to hash
    if stored == entered_passwd:
        profs.update_one(
            {"_id": entered_user},
            {"$set": {entered_user: generate_password_hash(entered_passwd)}},
        )
        return True

    return False


def buyFunc(token, amount, passwd, materialName, materialSubType=""):
    userNameData=tl.find_one({"token": token})
    username=userNameData['_id']
    material_price=price.find_one({"buyprices":{"$exists":True}}, {'_id':0})["buyprices"][materialName]
    if materialSubType=="":
        query={"_id":username}
        userData=profs.find_one(query)
        total=material_price*amount
        if verify_login(username, passwd):
            if userData["money"]>=total:
                update_operation={"$set":{"money": userData["money"]-total, materialName:userData[materialName]+amount}}
                profs.update_one(query, update_operation)
                return {"result":"Success"}
            else:
                return {"result":"Not Sufficient Funds"}
        else:
            return {"result":"Incorrect Password"}
    else:
        query={"_id":username}
        userData=profs.find_one(query)
        total=material_price[materialSubType]*amount
        if verify_login(username, passwd):
            if userData["money"]>=total:
                userData[materialName][materialSubType]+=amount
                update_operation={"$set":{"money": userData["money"]-total, materialName:userData[materialName]}}
                profs.update_one(query, update_operation)
                return {"result":"Success"}
            else:
                return {"result":"Not Sufficient Funds"}
        else:
            return {"result":"Incorrect Password"}

def sellFunc(token, amount, passwd, materialName, materialSubType=""):
    userNameData=tl.find_one({"token": token})
    username=userNameData['_id']
    material_price=price.find_one({"sellprices":{"$exists":True}}, {'_id':0})["sellprices"][materialName]
    if materialSubType=="":
        query={"_id":username}
        userData=profs.find_one(query)
        total=material_price*amount
        if verify_login(username, passwd):
            if userData[materialName]>=amount:
                update_operation={"$set":{"money": userData["money"]+total, materialName:userData[materialName]-amount}}
                profs.update_one(query, update_operation)
                return {"result":"Success"}
            else:
                return {"result":"Not Sufficient Quantity"}
        else:
            return {"result":"Incorrect Password"}
    else:
        query={"_id":username}
        userData=profs.find_one(query)
        total=material_price[materialSubType]*amount
        if verify_login(username, passwd):
            if userData[materialName][materialSubType]>=amount:
                userData[materialName][materialSubType]-=amount
                update_operation={"$set":{"money": userData["money"]+total, materialName:userData[materialName]}}
                profs.update_one(query, update_operation)
                return {"result":"Success"}
            else:
                return {"result":"Not Sufficient Quantity"}
        else:
            return {"result":"Incorrect Password"}

def sellRecipeFunc(token, amount, passwd, materialName, materialSubType=""):
    userNameData=tl.find_one({"token": token})
    username=userNameData['_id']
    material_price=price.find_one({"sellRecipe":{"$exists":True}}, {'_id':0})["sellRecipe"]["recipes"][materialName]
    if materialSubType=="":
        query={"_id":username}
        userData=profs.find_one(query)
        total=material_price*amount
        if verify_login(username, passwd):
            if userData["recipes"][materialName]>=amount:
                userData["recipes"][materialName]-=amount
                update_operation={"$set":{"money": userData["money"]+total, "recipes":userData["recipes"]}}
                profs.update_one(query, update_operation)
                return {"result":"Success"}
            else:
                return {"result":"Not Sufficient Quantity"}
        else:
            return {"result":"Incorrect Password"}
    else:
        query={"_id":username}
        userData=profs.find_one(query)
        total=material_price[materialSubType]*amount
        if verify_login(username, passwd):
            if userData["recipes"][materialName][materialSubType]>=amount:
                userData["recipes"][materialName][materialSubType]-=amount
                update_operation={"$set":{"money": userData["money"]+total, "recipes":userData["recipes"]}}
                profs.update_one(query, update_operation)
                return {"result":"Success"}
            else:
                return {"result":"Not Sufficient Quantity"}
        else:
            return {"result":"Incorrect Password"}

def getBuyPrices():
    prices=price.find_one({"_id":"buyprices"}, {"_id":0})
    return prices

def getSellPrices():
    pricesSell=price.find_one({"_id":"sellprices"}, {"_id":0})
    return pricesSell

def getRecipeSellPrices():
    pricesSellRecipe=price.find_one({"_id":"sellrecipe"}, {"_id":0})
    return pricesSellRecipe

def getCraftPrices():
    craftingPrices=price.find_one({"_id":"craftingprices"}, {"_id":0})
    return craftingPrices

def getRecReq(recipe_name, recipe_suptype):
    requirements=rawMaterialToRecipe.find_one({"_id":recipe_name})
    return requirements['requirements']

def craftRecipeFunc(token, amount, passwd, materialName, materialSubType=""):
    userNameData=tl.find_one({"token": token})
    username=userNameData['_id']
    material=[]
    if materialSubType=="":
        recipe_price=price.find_one({"_id":"craftingprices"}, {'_id':0})[materialName]
        rawMats=rawMaterialToRecipe.find_one({"recipes":{"$exists":True}}, {"_id":0})
        rawNeeds=rawMats["recipes"][materialName]
        material=rawNeeds.keys()
        query={"_id":username}
        userData=profs.find_one(query)
        total=recipe_price*amount
        if verify_login(username, passwd):
            if userData["money"]>=total:
                for w in material:
                    try:
                        j=rawNeeds[w].keys()
                        print(j)
                    except:
                        print(w.lower())
                        if userData[w.lower()]>=rawNeeds[w.lower()]*amount:
                                rawAmt=rawNeeds[w.lower()]*amount
                                userData["recipes"][materialName][materialSubType]+=amount
                                update_operation={"$set":{"money": userData["money"]-total, "recipes":userData["recipes"], w.lower():userData[w.lower()]-rawAmt}}
                                profs.update_one(query, update_operation)
                                if w==list(rawNeeds.keys())[-1]:
                                    return {"result":"Success"}
                                else:
                                    continue
                        else:
                            return{"result":"Not Sufficient Materials"}
                    else:
                        for t in j:
                            if userData[w][t]>=rawNeeds[w][t]*amount:
                                rawAmt=rawNeeds[w][t]*amount
                                userData["recipes"][materialName][materialSubType]+=amount
                                userData[w][t]-=rawAmt
                                update_operation={"$set":{"money": userData["money"]-total, "recipes":userData["recipes"], w.lower():userData[w.lower()]-rawAmt}}
                                profs.update_one(query, update_operation)
                                if t==list(rawNeeds[w].keys())[-1] and w==list(rawNeeds.keys())[-1]:
                                    return {"result":"Success"}
                                else:
                                    continue
                            else:
                                return{"result":"Not Sufficient Materials"}
            else:
                return {"result":"Not Sufficient Funds"}
        else:
            return {"result":"Incorrect Password"}
    else:
        recipe_price=price.find_one({"_id":"craftingprices"}, {'_id':0})[materialSubType]
        rawMats=rawMaterialToRecipe.find_one({"_id":materialSubType})
        print(rawMats)
        rawNeeds=rawMats["requirements"]
        for i in rawNeeds:
            material.append(i["item"])
        query={"_id":username}
        userData=profs.find_one(query)
        total=recipe_price*amount
        if verify_login(username, passwd):
            if userData["money"]>=total:
                for w in material:
                    try:
                        j=rawNeeds[w].keys()
                        print(j)
                    except:
                        print(w.lower())
                        if userData[w.lower()]>=rawNeeds[material.index(w)]["amount"]*amount:
                                rawAmt=rawNeeds[material.index(w)]["amount"]*amount
                                userData["recipes"][materialName][materialSubType]+=amount
                                update_operation={"$set":{"money": userData["money"]-total, "recipes":userData["recipes"], w.lower():userData[w.lower()]-rawAmt}}
                                profs.update_one(query, update_operation)
                                if w==material[-1]:
                                    return {"result":"Success"}
                        else:
                            return{"result":"Not Sufficient Materials"}
                    else:
                        for t in j:
                            if userData[w][t]>=rawNeeds[w][t]*amount:
                                rawAmt=rawNeeds[w][t]*amount
                                userData["recipes"][materialName][materialSubType]+=amount
                                userData[w][t]-=rawAmt
                                update_operation={"$set":{"money": userData["money"]-total, "recipes":userData["recipes"], w.lower():userData[w.lower()]-rawAmt}}
                                profs.update_one(query, update_operation)
                                if w==list(rawNeeds.keys())[-1] and t==list(rawNeeds[w.lower()].keys())[-1]:
                                    return {"result":"Success"}
                                else:
                                    continue
                            else:
                                return{"result":"Not Sufficient Materials"}
            else:
                return {"result":"Not Sufficient Funds"}
        else:
            return {"result":"Incorrect Password"}

def showInv(token):
    f=tl.find_one({"token":token})
    user=f["_id"]
    if profs.find_one({user: {'$exists': True}})!=None:
        l=profs.find_one({"_id":user},{"_id":0, user:0})
        return l

def passChange(user,oldPasswd,newPasswd):
    r=profs.find_one({user: {'$exists': True}})
    if r!=None:
        if profs.find_one({user:oldPasswd}):
            profs.update_one({user:oldPasswd},{"$set":{user: newPasswd}})
            return "password changed"
        else:
            return "wrong current password"
    else:
        return "no user"

def loginToken(user):
    token=tg.gen(50)
    if tl.find_one({"_id":user})!=None:
        tl.update_one({"_id":user},{"$set":{"token":token}})
    else:
        tl.insert_one({"_id":user, "token":token})
    return token


def tokenLogin(token):
    f=tl.find_one({"token":token})
    if f==None:
        return "Token not found!"
    else:
        return f["_id"]

def login(user, passwd):
    f=profs.find_one({user: {'$exists': True}})
    if f==None:
        return "User not found!"
    else:
        if verify_login(user, passwd):
            print(profs.distinct(user))
            print(type(profs.distinct(user)))
            return "correct!"
        else:
            return "incorrect!"
