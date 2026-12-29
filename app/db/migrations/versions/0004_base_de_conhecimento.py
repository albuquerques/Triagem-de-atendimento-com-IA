"""Acrescenta a base de conhecimento: `artigos` e as regras usadas em cada classificação.

Nada do que já existe muda de significado. As duas tabelas nascem vazias: as
regras iniciais entram depois, pelo comando `python -m app.carregar_regras`, para
o esquema não carregar conteúdo editorial junto.

A volta apaga as duas tabelas. Nenhum ticket, classificação ou mensagem depende
delas, então a volta não perde atendimento nenhum — perde só as regras e o
registro de quais delas cada classificação usou.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import TSVECTOR

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TITULO_MAXIMO = 120
CONTEUDO_MAXIMO = 2000

CONFIGURACAO_DE_BUSCA = "portuguese"
# O título pesa mais que o conteúdo na ordenação da busca. `A` e `B` são os dois
# primeiros pesos do `ts_rank`, 1.0 e 0.4 nos valores padrão.
VETOR_DE_BUSCA = (
    f"setweight(to_tsvector('{CONFIGURACAO_DE_BUSCA}', titulo), 'A')"
    f" || setweight(to_tsvector('{CONFIGURACAO_DE_BUSCA}', conteudo), 'B')"
)


def upgrade() -> None:
    op.create_table(
        "artigos",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("chave", sa.Text()),
        sa.Column("titulo", sa.Text(), nullable=False),
        sa.Column("conteudo", sa.Text(), nullable=False),
        sa.Column(
            "categoria",
            sa.Enum(
                "financeiro", "acesso_conta", "cancelamento", "problema_tecnico", "outros",
                name="ck_artigos_categoria", native_enum=False, create_constraint=True,
            ),
        ),
        sa.Column("ativo", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "atualizado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        # O vetor fica guardado junto da linha, então a busca não recalcula o
        # texto de cada artigo e uma edição pelo painel já atualiza o índice.
        sa.Column(
            "busca",
            TSVECTOR(),
            sa.Computed(VETOR_DE_BUSCA, persisted=True),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"char_length(btrim(titulo)) BETWEEN 1 AND {TITULO_MAXIMO}",
            name="ck_artigos_titulo",
        ),
        sa.CheckConstraint(
            f"char_length(btrim(conteudo)) BETWEEN 1 AND {CONTEUDO_MAXIMO}",
            name="ck_artigos_conteudo",
        ),
    )
    # A chave identifica as regras do arquivo versionado, para a carga poder
    # rodar de novo sem duplicar. Artigo criado pelo painel não tem chave.
    op.create_index(
        "ux_artigos_chave",
        "artigos",
        ["chave"],
        unique=True,
        postgresql_where=sa.text("chave IS NOT NULL"),
    )
    # A busca só olha os artigos ativos, então o índice guarda só eles.
    op.create_index(
        "ix_artigos_busca",
        "artigos",
        ["busca"],
        postgresql_using="gin",
        postgresql_where=sa.text("ativo"),
    )

    op.create_table(
        "classificacao_artigos",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "classificacao_id",
            sa.BigInteger(),
            sa.ForeignKey("classificacoes.id"),
            nullable=False,
        ),
        sa.Column(
            "artigo_id", sa.BigInteger(), sa.ForeignKey("artigos.id"), nullable=False
        ),
        # Cópia do artigo no momento da classificação: a sugestão nasceu daquela
        # redação, e editar a regra depois não pode reescrever o histórico.
        sa.Column("titulo", sa.Text(), nullable=False),
        sa.Column("conteudo", sa.Text(), nullable=False),
        sa.CheckConstraint(
            f"char_length(btrim(titulo)) BETWEEN 1 AND {TITULO_MAXIMO}",
            name="ck_classificacao_artigos_titulo",
        ),
        sa.CheckConstraint(
            f"char_length(btrim(conteudo)) BETWEEN 1 AND {CONTEUDO_MAXIMO}",
            name="ck_classificacao_artigos_conteudo",
        ),
    )
    # Uma regra entra uma vez por classificação: a IA pode repetir o mesmo id na
    # resposta, e isso não é uma segunda regra.
    op.create_index(
        "ux_classificacao_artigos",
        "classificacao_artigos",
        ["classificacao_id", "artigo_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_table("classificacao_artigos")
    op.drop_table("artigos")
