"""A migração 0005 em um banco que já tinha atendimento e base de conhecimento.

Como a 0004, ela roda em um banco só dela, criado e descartado pelo teste: o que
importa aqui é o caminho de um banco em uso, com ticket, classificação, mensagem
e regra já gravados, e não o esquema em `head` que o resto da suíte vê.

A 0005 só acrescenta, então o teste cobra duas coisas: nada do que existia muda,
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

BANCO = "atendimento_migracao_login"

TICKET = ("Bruno Lima", "bruno@exemplo.test", "Não consigo entrar na minha conta.")
CHEGADA = datetime(2026, 12, 28, 10, 15, tzinfo=UTC)
REGRA = ("senha-e-bloqueio", "Senha e bloqueio", "Texto fictício da regra.")

TABELAS_NOVAS = {"usuarios", "sessoes", "limites_de_acesso"}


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
    """Deixa o banco na 0004, com o que a 0005 vai encontrar."""
    config = _configuracao(banco_da_migracao.url.render_as_string(hide_password=False))
    command.upgrade(config, "0004")

    nome, email, mensagem = TICKET
    chave, titulo, conteudo = REGRA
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
                " 'acesso_conta', 'alta', 'Sem acesso', 'Vamos destravar.')"
            ),
            {"ticket": ticket_id},
        )
        conexao.execute(
            text(
                "INSERT INTO artigos (chave, titulo, conteudo)"
                " VALUES (:chave, :titulo, :conteudo)"
            ),
            {"chave": chave, "titulo": titulo, "conteudo": conteudo},
        )
    return config


def _atendimento(engine) -> list[tuple]:
    with engine.connect() as conexao:
        return list(
            conexao.execute(
                text(
                    "SELECT t.nome, t.email, t.status, c.assunto, m.texto, a.chave"
                    " FROM tickets t"
                    " JOIN classificacoes c ON c.ticket_id = t.id"
                    " JOIN mensagens m ON m.ticket_id = t.id"
                    " CROSS JOIN artigos a"
                    " ORDER BY t.id"
                )
            )
        )


ESPERADO = [(TICKET[0], TICKET[1], "classificado", "Sem acesso", TICKET[2], REGRA[0])]


def test_a_migracao_cria_as_tabelas_sem_tocar_no_que_existia(
    banco_da_migracao, com_atendimento_anterior
):
    assert _atendimento(banco_da_migracao) == ESPERADO
    assert TABELAS_NOVAS & set(inspect(banco_da_migracao).get_table_names()) == set()

    command.upgrade(com_atendimento_anterior, "head")

    inspetor = inspect(banco_da_migracao)
    assert TABELAS_NOVAS <= set(inspetor.get_table_names())
    assert _atendimento(banco_da_migracao) == ESPERADO
    # As três nascem vazias: nenhuma credencial vem no esquema.
    with banco_da_migracao.connect() as conexao:
        for tabela in TABELAS_NOVAS:
            assert conexao.execute(text(f"SELECT count(*) FROM {tabela}")).scalar() == 0


def test_a_sessao_aponta_para_o_usuario_e_cai_junto_com_ele(
    banco_da_migracao, com_atendimento_anterior
):
    command.upgrade(com_atendimento_anterior, "head")

    vinculos = inspect(banco_da_migracao).get_foreign_keys("sessoes")
    assert any(
        vinculo["constrained_columns"] == ["usuario_id"]
        and vinculo["referred_table"] == "usuarios"
        and vinculo["options"].get("ondelete") == "CASCADE"
        for vinculo in vinculos
    )


def test_os_indices_que_as_consultas_usam_existem(
    banco_da_migracao, com_atendimento_anterior
):
    command.upgrade(com_atendimento_anterior, "head")
    inspetor = inspect(banco_da_migracao)

    def indices(tabela):
        return {indice["name"]: indice for indice in inspetor.get_indexes(tabela)}

    assert indices("usuarios")["ux_usuarios_nome"]["unique"]
    sessoes = indices("sessoes")
    assert sessoes["ux_sessoes_token"]["unique"]
    # A limpeza das vencidas varre por `expira_em`; a troca de senha, por usuário.
    assert "ix_sessoes_expira_em" in sessoes
    assert "ix_sessoes_usuario_id" in sessoes
    limites = indices("limites_de_acesso")
    assert limites["ix_limites_de_acesso_busca"]["column_names"] == [
        "tipo",
        "endereco_hash",
        "criado_em",
    ]
    assert "ix_limites_de_acesso_criado_em" in limites


def test_a_volta_apaga_as_tres_tabelas_e_deixa_o_banco_aplicavel(
    banco_da_migracao, com_atendimento_anterior
):
    command.upgrade(com_atendimento_anterior, "head")

    command.downgrade(com_atendimento_anterior, "0004")

    assert TABELAS_NOVAS & set(inspect(banco_da_migracao).get_table_names()) == set()
    # O atendimento continua inteiro: a volta não perde ticket nenhum.
    assert _atendimento(banco_da_migracao) == ESPERADO

    command.upgrade(com_atendimento_anterior, "head")

    assert TABELAS_NOVAS <= set(inspect(banco_da_migracao).get_table_names())
    assert _atendimento(banco_da_migracao) == ESPERADO
