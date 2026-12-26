"""pilot features: prospect, preaudit, preaudit_item, pilot tables; user.active / must_change_password"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    # 0001 uses create_all from the *current* models, so on a fresh DB these already exist.
    # This revision is therefore idempotent: it only adds what an older database lacks.
    from app import models  # noqa: F401
    from app.db import Base
    bind = op.get_bind()
    Base.metadata.create_all(bind)
    insp = sa.inspect(bind)
    have = {c["name"] for c in insp.get_columns("user")}
    if "active" not in have:
        op.add_column("user", sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=True))
    if "must_change_password" not in have:
        op.add_column("user", sa.Column("must_change_password", sa.Boolean(), server_default="0", nullable=True))


def downgrade() -> None:
    for t in ("pilot", "preaudit_item", "preaudit", "prospect"):
        op.drop_table(t)
