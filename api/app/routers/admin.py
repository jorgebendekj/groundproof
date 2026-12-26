"""Organization and user management (admin only): onboarding pilot clients without touching the database."""
from __future__ import annotations

import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import mailer
from ..config import get_settings
from ..db import get_db
from ..models import ROLES, Organization, User
from ..security import audit, hash_password, require

router = APIRouter(prefix="/admin")
DB = Annotated[Session, Depends(get_db)]
ADMIN = require("admin")


def user_out(u: User) -> dict[str, Any]:
    return {"id": u.id, "email": u.email, "role": u.role, "organization_id": u.organization_id,
            "active": u.active is not False, "must_change_password": bool(u.must_change_password),
            "created_at": u.created_at.isoformat() if u.created_at else None}


@router.get("/organizations")
def orgs(db: DB, user: Annotated[User, Depends(require("admin", "analyst"))]):
    return [{"id": o.id, "name": o.name} for o in db.scalars(select(Organization).order_by(Organization.name)).all()]


class OrgIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)


@router.post("/organizations")
def add_org(body: OrgIn, db: DB, user: Annotated[User, Depends(ADMIN)]):
    name = body.name.strip()
    if db.scalars(select(Organization).where(Organization.name == name)).first():
        raise HTTPException(409, "Organization already exists")
    o = Organization(name=name)
    db.add(o)
    db.flush()
    audit(db, user, "org_create", "organization", o.id, None, {"name": name})
    db.commit()
    return {"id": o.id, "name": o.name}


@router.get("/users")
def users(db: DB, user: Annotated[User, Depends(ADMIN)]):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.id)).all()]


class UserIn(BaseModel):
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+$")
    role: str
    organization_id: int | None = None
    password: str | None = Field(default=None, min_length=10, max_length=200)


def _invite_text(email: str, temp: str) -> tuple[str, str]:
    base = get_settings().public_base_url.rstrip("/") or "<your GroundProof address>"
    return ("Your GroundProof account",
            f"Hello,\n\nan account was created for you.\n\nAddress: {base}/console/\nUser: {email}\n"
            f"Temporary password: {temp}\n\nYou will be asked to choose a new password at first login.\n")


@router.post("/users")
def add_user(body: UserIn, db: DB, user: Annotated[User, Depends(ADMIN)]):
    if body.role not in ROLES:
        raise HTTPException(422, f"role must be one of {ROLES}")
    if body.role in ("buyer",) and not body.organization_id:
        raise HTTPException(422, "buyers need an organization")
    if body.organization_id and not db.get(Organization, body.organization_id):
        raise HTTPException(422, "Unknown organization")
    email = body.email.strip().lower()
    if db.scalars(select(User).where(User.email == email)).first():
        raise HTTPException(409, "A user with this email already exists")
    temp = body.password or secrets.token_urlsafe(10)
    u = User(email=email, password_hash=hash_password(temp), role=body.role, organization_id=body.organization_id,
             must_change_password=True)
    db.add(u)
    db.flush()
    audit(db, user, "user_create", "user", u.id, None, {"email": email, "role": body.role})
    db.commit()
    subj, text = _invite_text(email, temp)
    sent = False
    try:
        sent = mailer.send(email, subj, text)
    except Exception:  # noqa: BLE001  SMTP trouble must not lose the new account
        sent = False
    return {**user_out(u), "temp_password": temp, "emailed": sent, "invite_text": None if sent else text}


class UserPatch(BaseModel):
    role: str | None = None
    active: bool | None = None
    organization_id: int | None = None


@router.patch("/users/{uid}")
def patch_user(uid: int, body: UserPatch, db: DB, user: Annotated[User, Depends(ADMIN)]):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    before = user_out(u)
    if u.id == user.id and (body.active is False or (body.role and body.role != "admin")):
        raise HTTPException(409, "You cannot disable or demote yourself")
    if body.role is not None:
        if body.role not in ROLES:
            raise HTTPException(422, f"role must be one of {ROLES}")
        u.role = body.role
    if body.active is not None:
        u.active = body.active
    if body.organization_id is not None:
        if not db.get(Organization, body.organization_id):
            raise HTTPException(422, "Unknown organization")
        u.organization_id = body.organization_id
    audit(db, user, "user_update", "user", u.id, before, user_out(u))
    db.commit()
    return user_out(u)


@router.post("/users/{uid}/reset-password")
def reset_password(uid: int, db: DB, user: Annotated[User, Depends(ADMIN)]):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    temp = secrets.token_urlsafe(10)
    u.password_hash = hash_password(temp)
    u.must_change_password = True
    audit(db, user, "password_reset", "user", u.id)
    db.commit()
    subj, text = _invite_text(u.email, temp)
    sent = False
    try:
        sent = mailer.send(u.email, subj.replace("Your", "Reset: your"), text)
    except Exception:  # noqa: BLE001
        sent = False
    return {"id": u.id, "email": u.email, "temp_password": temp, "emailed": sent,
            "note": "Shown once. The user must choose a new password at first login."}
