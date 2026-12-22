"""Adiciona a data de resolução do ticket."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tickets",
        sa.Column("resolvido_em", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "ck_tickets_resolvido_classificado",
        "tickets",
        "resolvido_em IS NULL OR status = 'classificado'",
    )


def downgrade() -> None:
    op.drop_constraint("ck_tickets_resolvido_classificado", "tickets", type_="check")
    op.drop_column("tickets", "resolvido_em")
