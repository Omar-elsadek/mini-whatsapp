"""Create groups and list the signed-in user's groups."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from server.auth.auth_routes import require_user
from server.core.storage import db as database

router = APIRouter(prefix="/api")


class NewGroup(BaseModel):
    name: str
    members: list[str]


@router.post("/groups")
def create_group(group: NewGroup, username: str = Depends(require_user)):
    name = group.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Enter a group name.")
    for member in group.members:
        if not database.user_exists(member):
            raise HTTPException(status_code=400, detail=f"Unknown user: {member}")
    group_id = database.create_group(name, group.members, username)
    return {"id": group_id, "name": name, "members": database.get_group_members(group_id)}


@router.get("/groups")
def list_groups(username: str = Depends(require_user)):
    return database.get_user_groups(username)
