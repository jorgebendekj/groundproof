"""Schema creation and (optional) demo seeding. Alembic manages production schema; this keeps dev zero-setup."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import Base, engine
from .models import Organization, User
from .security import hash_password

FIXTURES = Path(__file__).resolve().parents[2] / "demo" / "fixtures"


def ensure_columns() -> list[str]:
    """Add nullable/defaulted columns that newer models have but an older local DB lacks (no Alembic needed)."""
    from sqlalchemy import inspect, text
    added: list[str] = []
    insp = inspect(engine)
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in have:
                continue
            ddl = col.type.compile(engine.dialect)
            default = ""
            sd = getattr(col.server_default, "arg", None)
            if sd is not None:
                default = f" DEFAULT {sd.compile(dialect=engine.dialect) if hasattr(sd, 'compile') else sd}"
            with engine.begin() as conn:
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ddl}{default}'))
            added.append(f"{table.name}.{col.name}")
    return added


def init_db() -> None:
    Base.metadata.create_all(engine)
    ensure_columns()


def ensure_user(db: Session, email: str, password: str, role: str, org_id: int | None) -> User:
    u = db.scalars(select(User).where(User.email == email)).first()
    if not u:
        u = User(email=email, password_hash=hash_password(password), role=role, organization_id=org_id)
        db.add(u)
        db.flush()
    return u


def seed(db: Session) -> None:
    s = get_settings()
    org = db.scalars(select(Organization).where(Organization.name == "GroundProof Ops")).first()
    if not org:
        org = Organization(name="GroundProof Ops")
        db.add(org)
        db.flush()
    ensure_user(db, s.admin_email, s.admin_password, "admin", org.id)
    if s.demo_seed:
        buyer_org = db.scalars(select(Organization).where(Organization.name == "Demo Importer GmbH")).first()
        if not buyer_org:
            buyer_org = Organization(name="Demo Importer GmbH")
            db.add(buyer_org)
            db.flush()
        ensure_user(db, "analyst@example.com", "demo-analyst", "analyst", org.id)
        ensure_user(db, "buyer@example.com", "demo-buyer", "buyer", buyer_org.id)
        ensure_user(db, "field@example.com", "demo-field", "field_partner", org.id)
    db.commit()
