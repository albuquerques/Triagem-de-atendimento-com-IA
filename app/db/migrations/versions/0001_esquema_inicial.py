"""Cria tickets, classificações e tentativas de IA."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tickets",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("mensagem", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pendente",
                "classificado",
                "revisao_manual",
                name="ck_tickets_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="pendente",
            nullable=False,
        ),
        sa.Column("tentativas", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "proxima_tentativa_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("tentativas >= 0", name="ck_tickets_tentativas"),
    )
    op.create_index(
        "ix_tickets_pendentes",
        "tickets",
        ["proxima_tentativa_em", "id"],
        postgresql_where=sa.text("status = 'pendente'"),
    )
    op.create_table(
        "classificacoes",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("ticket_id", sa.BigInteger(), sa.ForeignKey("tickets.id"), nullable=False),
        sa.Column(
            "origem",
            sa.Enum(
                "ia", "manual", name="ck_classificacoes_origem", native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "categoria",
            sa.Enum(
                "financeiro", "acesso_conta", "cancelamento", "problema_tecnico", "outros",
                name="ck_classificacoes_categoria", native_enum=False, create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "prioridade",
            sa.Enum(
                "baixa", "media", "alta", name="ck_classificacoes_prioridade", native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("assunto", sa.Text(), nullable=False),
        sa.Column("resposta_sugerida", sa.Text(), nullable=False),
        sa.Column("modelo", sa.Text()),
        sa.Column("versao_prompt", sa.Text()),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_classificacoes_ticket_id", "classificacoes", ["ticket_id"])
    op.create_table(
        "tentativas_ia",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("ticket_id", sa.BigInteger(), sa.ForeignKey("tickets.id"), nullable=False),
        sa.Column("resultado", sa.Text(), nullable=False),
        sa.Column("erro", sa.Text()),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_tentativas_ia_ticket_id", "tentativas_ia", ["ticket_id"])


def downgrade() -> None:
    op.drop_table("tentativas_ia")
    op.drop_table("classificacoes")
    op.drop_table("tickets")
