"""Acrescenta o login do painel: `usuarios`, `sessoes` e `limites_de_acesso`.

Nada do que já existe muda de significado, e as três tabelas nascem vazias. O
primeiro usuário entra depois, por `python -m app.criar_usuario`, para o esquema
não carregar credencial nenhuma.

A volta apaga as três. Nenhum ticket, classificação, mensagem ou regra depende
delas, então a volta não perde atendimento — perde os usuários, as sessões
abertas e os contadores de tentativa, que são justamente o que se pode refazer
com um comando.
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

NOME_MAXIMO = 60


def upgrade() -> None:
    op.create_table(
        "usuarios",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("nome", sa.Text(), nullable=False),
        # O `scrypt` com os parâmetros juntos, no formato
        # `scrypt$n=...,r=...,p=...,dklen=...$<sal>$<derivado>`. Na linha, e não
        # no código, para o custo poder subir sem invalidar as senhas de quem já
        # existe: a verificação usa os parâmetros daquela linha.
        sa.Column("senha_hash", sa.Text(), nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "senha_trocada_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"char_length(btrim(nome)) BETWEEN 1 AND {NOME_MAXIMO}",
            name="ck_usuarios_nome",
        ),
    )
    op.create_index("ux_usuarios_nome", "usuarios", ["nome"], unique=True)

    op.create_table(
        "sessoes",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "usuario_id",
            sa.BigInteger(),
            # A sessão não sobrevive ao usuário: apagar a conta tem de fechar as
            # portas que ela abriu.
            sa.ForeignKey("usuarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # O hash do token, nunca o token. Um dump não entrega sessão viva.
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ux_sessoes_token", "sessoes", ["token_hash"], unique=True)
    # A limpeza das vencidas roda a cada login e varre por `expira_em`.
    op.create_index("ix_sessoes_expira_em", "sessoes", ["expira_em"])
    # A troca de senha apaga todas as sessões daquele usuário.
    op.create_index("ix_sessoes_usuario_id", "sessoes", ["usuario_id"])

    op.create_table(
        "limites_de_acesso",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "tipo",
            sa.Enum(
                "login_usuario_ip",
                "login_ip",
                "formulario_ip",
                name="ck_limites_de_acesso_tipo",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        # `sha256` da forma normalizada do endereço: IPv4 inteiro, IPv6 por /64.
        # Tira o endereço em claro da tabela e dos backups; não é segredo contra
        # quem tem o banco, porque o espaço do IPv4 é pequeno o bastante para ser
        # varrido. O que limita a exposição é a linha viver minutos.
        sa.Column("endereco_hash", sa.Text(), nullable=False),
        # O nome, e não o id, para a contagem do par usuário + IP valer também
        # para um nome que não existe — senão a varredura de nomes escaparia.
        sa.Column("usuario", sa.Text()),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_limites_de_acesso_busca",
        "limites_de_acesso",
        ["tipo", "endereco_hash", "criado_em"],
    )
    # A limpeza do fim da janela varre por data, sem olhar tipo nem endereço.
    op.create_index(
        "ix_limites_de_acesso_criado_em", "limites_de_acesso", ["criado_em"]
    )


def downgrade() -> None:
    op.drop_table("limites_de_acesso")
    op.drop_table("sessoes")
    op.drop_table("usuarios")
