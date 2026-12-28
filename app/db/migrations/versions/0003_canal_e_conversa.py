"""Acrescenta o canal de origem do ticket e a conversa em `mensagens`.

Os tickets de hoje vieram todos do formulário, então `canal` entra com padrão
`formulario` e nenhum deles muda de significado. O e-mail passa a ser opcional,
porque no Telegram o cliente não informa endereço, e uma restrição garante que
ele continua obrigatório no formulário.

A volta é destrutiva por natureza: um ticket do Telegram não cabe no esquema
anterior, que exige e-mail e não tem onde guardar o chat. O `downgrade` apaga
esses tickets e os registros ligados a eles.
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TEXTO_MAXIMO = 4096


def upgrade() -> None:
    op.add_column(
        "tickets",
        sa.Column(
            "canal",
            sa.Enum(
                "formulario",
                "telegram",
                name="ck_tickets_canal",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="formulario",
            nullable=False,
        ),
    )
    op.add_column("tickets", sa.Column("telegram_chat_id", sa.BigInteger(), nullable=True))
    op.alter_column("tickets", "email", existing_type=sa.Text(), nullable=True)
    op.create_check_constraint(
        "ck_tickets_canal_formulario",
        "tickets",
        "canal <> 'formulario' OR (email IS NOT NULL AND telegram_chat_id IS NULL)",
    )
    op.create_check_constraint(
        "ck_tickets_canal_telegram",
        "tickets",
        "canal <> 'telegram' OR telegram_chat_id IS NOT NULL",
    )
    op.create_index(
        "ux_tickets_chat_aberto",
        "tickets",
        ["telegram_chat_id"],
        unique=True,
        postgresql_where=sa.text("telegram_chat_id IS NOT NULL AND resolvido_em IS NULL"),
    )

    op.create_table(
        "mensagens",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("ticket_id", sa.BigInteger(), sa.ForeignKey("tickets.id"), nullable=False),
        sa.Column(
            "autor",
            sa.Enum(
                "cliente", "atendente", "sistema",
                name="ck_mensagens_autor", native_enum=False, create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("telegram_chat_id", sa.BigInteger()),
        sa.Column("telegram_message_id", sa.BigInteger()),
        sa.Column("chave_envio", sa.Uuid()),
        sa.Column(
            "envio_estado",
            sa.Enum(
                "pendente", "enviando", "enviado", "falhou",
                name="ck_mensagens_envio_estado", native_enum=False, create_constraint=True,
            ),
        ),
        sa.Column("envio_tentativas", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("envio_proxima_tentativa_em", sa.DateTime(timezone=True)),
        sa.Column("envio_erro", sa.Text()),
        sa.CheckConstraint(
            f"char_length(btrim(texto)) BETWEEN 1 AND {TEXTO_MAXIMO}",
            name="ck_mensagens_texto",
        ),
        sa.CheckConstraint("envio_tentativas >= 0", name="ck_mensagens_envio_tentativas"),
        sa.CheckConstraint(
            "autor <> 'cliente' OR envio_estado IS NULL",
            name="ck_mensagens_envio_do_cliente",
        ),
        sa.CheckConstraint(
            "(envio_estado IS NULL) = (chave_envio IS NULL)",
            name="ck_mensagens_envio_com_chave",
        ),
        sa.CheckConstraint(
            "telegram_message_id IS NULL OR telegram_chat_id IS NOT NULL",
            name="ck_mensagens_telegram_par",
        ),
    )
    op.create_index("ix_mensagens_ticket_id", "mensagens", ["ticket_id", "id"])
    op.create_index(
        "ux_mensagens_telegram",
        "mensagens",
        ["telegram_chat_id", "telegram_message_id"],
        unique=True,
        postgresql_where=sa.text("telegram_message_id IS NOT NULL"),
    )
    op.create_index(
        "ux_mensagens_chave_envio",
        "mensagens",
        ["chave_envio"],
        unique=True,
        postgresql_where=sa.text("chave_envio IS NOT NULL"),
    )
    op.create_index(
        "ix_mensagens_envio_pendente",
        "mensagens",
        ["envio_proxima_tentativa_em", "id"],
        postgresql_where=sa.text("envio_estado = 'pendente'"),
    )

    # Cada ticket já existente começa a conversa com a mensagem que o criou. A
    # data é a do ticket, não a da migração, para a conversa ficar na ordem em
    # que aconteceu.
    op.execute(
        """
        INSERT INTO mensagens (ticket_id, autor, texto, criado_em)
        SELECT id, 'cliente', mensagem, criado_em FROM tickets ORDER BY id
        """
    )


def downgrade() -> None:
    op.drop_table("mensagens")
    # Um ticket do Telegram não cabe no esquema anterior. Os registros ligados a
    # ele saem antes, porque apontam para a linha apagada.
    for tabela in ("tentativas_ia", "classificacoes"):
        op.execute(
            f"DELETE FROM {tabela} WHERE ticket_id IN"
            " (SELECT id FROM tickets WHERE canal = 'telegram')"
        )
    op.execute("DELETE FROM tickets WHERE canal = 'telegram'")
    op.drop_index("ux_tickets_chat_aberto", "tickets")
    op.drop_constraint("ck_tickets_canal_telegram", "tickets", type_="check")
    op.drop_constraint("ck_tickets_canal_formulario", "tickets", type_="check")
    op.alter_column("tickets", "email", existing_type=sa.Text(), nullable=False)
    op.drop_column("tickets", "telegram_chat_id")
    op.drop_column("tickets", "canal")
