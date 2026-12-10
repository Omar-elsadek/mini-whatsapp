"""Registration, login, and account data endpoints."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from server.core.storage import db as database

router = APIRouter(prefix="/api")


class Credentials(BaseModel):
    username: str
    password: str


def require_user(token: Annotated[str, Query()] = "") -> str:
    username = database.user_from_token(token)
    if username is None:
        raise HTTPException(status_code=401, detail="Invalid or missing session token.")
    return username


@router.post("/register")
def register(credentials: Credentials):
    username = credentials.username.strip()
    password = credentials.password
    if not username or not password:
        raise HTTPException(status_code=400, detail="Enter a username and password.")
    try:
        created = database.create_user(username, password)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if not created:
        raise HTTPException(status_code=400, detail="Username is already taken.")
    return {"ok": True, "token": database.create_token(username)}


@router.post("/login")
def login(credentials: Credentials):
    username = credentials.username.strip()
    if not database.verify_user(username, credentials.password):
        raise HTTPException(status_code=401, detail="Incorrect username or password.")
    return {"ok": True, "token": database.create_token(username)}


@router.get("/history")
def history(token: str = ""):
    return database.get_history(require_user(token))


@router.get("/users")
def users(token: str = ""):
    require_user(token)
    return database.list_users()
