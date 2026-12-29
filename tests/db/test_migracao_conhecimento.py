"""A migração 0004 em um banco que já tinha atendimento gravado.

Como a 0003, ela roda em um banco só dela, criado e descartado pelo teste: o que
importa aqui é o caminho de um banco em produção, com tickets e classificações
já gravados, e não o esquema em `head` que o resto da suíte vê.

A 0004 só acrescenta, então o teste cobra duas coisas: nada do atendimento muda,
e a volta deixa o banco aplicável de novo.
"""

from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import ProgrammingError

from app.db.conexao import criar_engine
from tests.db.conftest import ALEMBIC_INI

BANCO = "atendimento_migracao_conhecimento"

TICKET = ("Ana Souza", "ana@exemplo.test", "Minha fatura veio em duplicidade.")
CHEGADA = datetime(2026, 12, 20, 9, 30, tzinfo=UTC)

TABELAS_NOVAS = {"artigos", "classificacao_artigos"}


def _configuracao(url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.attributes["database_url"] = url
    return config


@pytest.fixture
def banco_da_migracao(banco_teste):
    """Um banco vazio só para esta suíte, apagado no fim."""
    url = banco_teste.url.set(database=BANCO)
    with banco_teste.connect().execution_options(
        isolation_level="AUTOCOMMIT"
    ) as conexao:
        try:
            conexao.execute(text(f'DROP DATABASE IF EXISTS "{BANCO}" WITH (FORCE)'))
            conexao.execute(text(f'CREATE DATABASE "{BANCO}"'))
        except ProgrammingError as erro:
            pytest.skip(f"Sem permissão para criar o banco da migração: {erro}")

    engine = criar_engine(url.render_as_string(hide_password=False))
    try:
        yield engine
    finally:
        engine.dispose()
        with banco_teste.connect().execution_options(
            isolation_level="AUTOCOMMIT"
        ) as conexao:
            conexao.execute(text(f'DROP DATABASE IF EXISTS "{BANCO}" WITH (FORCE)'))


@pytest.fixture
def com_atendimento_anterior(banco_da_migracao):
    """Deixa o banco na 0003, com o atendimento que a 0004 vai encontrar."""
    config = _configuracao(banco_da_migracao.url.render_as_string(hide_password=False))
    command.upgrade(config, "0003")

    nome, email, mensagem = TICKET
    with banco_da_migracao.begin() as conexao:
        ticket_id = conexao.execute(
            text(
                "INSERT INTO tickets (nome, email, mensagem, status, criado_em,"
                " proxima_tentativa_em) VALUES (:nome, :email, :mensagem,"
                " 'classificado', :chegada, :chegada) RETURNING id"
            ),
            {"nome": nome, "email": email, "mensagem": mensagem, "chegada": CHEGADA},
        ).scalar_one()
        conexao.execute(
            text(
                "INSERT INTO mensagens (ticket_id, autor, texto, criado_em)"
                " VALUES (:ticket, 'cliente', :texto, :chegada)"
            ),
            {"ticket": ticket_id, "texto": mensagem, "chegada": CHEGADA},
        )
        conexao.execute(
            text(
                "INSERT INTO classificacoes (ticket_id, origem, categoria,"
                " prioridade, assunto, resposta_sugerida) VALUES (:ticket, 'ia',"
                " 'financeiro', 'alta', 'Cobrança em duplicidade', 'Vamos conferir.')"
            ),
            {"ticket": ticket_id},
        )
    return config


def _atendimento(engine) -> list[tuple]:
    with engine.connect() as conexao:
        return list(
            conexao.execute(
                text(
                    "SELECT t.nome, t.email, t.status, c.assunto, m.texto"
                    " FROM tickets t"
                    " JOIN classificacoes c ON c.ticket_id = t.id"
                    " JOIN mensagens m ON m.ticket_id = t.id"
                    " ORDER BY t.id"
                )
            )
        )


ESPERADO = [(TICKET[0], TICKET[1], "classificado", "Cobrança em duplicidade", TICKET[2])]


def test_a_migracao_cria_as_tabelas_sem_tocar_no_atendimento(
    banco_da_migracao, com_atendimento_anterior
):
    assert _atendimento(banco_da_migracao) == ESPERADO

    command.upgrade(com_atendimento_anterior, "head")

    assert TABELAS_NOVAS <= set(inspect(banco_da_migracao).get_table_names())
    assert _atendimento(banco_da_migracao) == ESPERADO
    with banco_da_migracao.connect() as conexao:
        assert conexao.execute(text("SELECT count(*) FROM artigos")).scalar_one() == 0


def test_a_migracao_cria_o_indice_da_busca_e_a_chave_unica(
    banco_da_migracao, com_atendimento_anterior
):
    command.upgrade(com_atendimento_anterior, "head")
    indices = inspect(banco_da_migracao).get_indexes("artigos")

    por_nome = {indice["name"]: indice for indice in indices}
    assert por_nome["ix_artigos_busca"]["column_names"] == ["busca"]
    assert por_nome["ux_artigos_chave"]["unique"] is True
    # A busca lê só os artigos ativos, então o índice guarda só eles.
    assert "ativo" in str(por_nome["ix_artigos_busca"].get("dialect_options", {}))

    vinculos = inspect(banco_da_migracao).get_foreign_keys("classificacao_artigos")
    referidas = {vinculo["referred_table"] for vinculo in vinculos}
    assert referidas == {"classificacoes", "artigos"}


def test_o_vetor_da_busca_e_preenchido_pelo_banco(
    banco_da_migracao, com_atendimento_anterior
):
    """A coluna é gerada: a carga e o painel gravam só o texto."""
    command.upgrade(com_atendimento_anterior, "head")

    with banco_da_migracao.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO artigos (titulo, conteudo) VALUES"
                " ('Reembolso da assinatura', 'Devolvemos em até 7 dias.')"
            )
        )
    with banco_da_migracao.connect() as conexao:
        vetor = conexao.execute(text("SELECT busca::text FROM artigos")).scalar_one()

    # `reembols` com peso A vem do título; `devolv` com peso B, do conteúdo.
    assert "'reembols':1A" in vetor
    assert "B" in vetor


def test_a_volta_e_a_ida_de_novo_preservam_o_atendimento(
    banco_da_migracao, com_atendimento_anterior
):
    command.upgrade(com_atendimento_anterior, "head")
    with banco_da_migracao.begin() as conexao:
        artigo_id = conexao.execute(
            text(
                "INSERT INTO artigos (chave, titulo, conteudo) VALUES"
                " ('reembolso-de-assinatura', 'Reembolso', 'Em até 7 dias.')"
                " RETURNING id"
            )
        ).scalar_one()
        conexao.execute(
            text(
                "INSERT INTO classificacao_artigos (classificacao_id, artigo_id,"
                " titulo, conteudo) SELECT c.id, :artigo, 'Reembolso',"
                " 'Em até 7 dias.' FROM classificacoes c"
            ),
            {"artigo": artigo_id},
        )

    command.downgrade(com_atendimento_anterior, "0003")

    assert not TABELAS_NOVAS & set(inspect(banco_da_migracao).get_table_names())
    assert _atendimento(banco_da_migracao) == ESPERADO

    command.upgrade(com_atendimento_anterior, "head")

    assert TABELAS_NOVAS <= set(inspect(banco_da_migracao).get_table_names())
    assert _atendimento(banco_da_migracao) == ESPERADO
