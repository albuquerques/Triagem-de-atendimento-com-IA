"""A migração 0003 em um banco que já tinha tickets, na ida e na volta.

Os testes das outras migrações olham o esquema em `head`. Aqui o que importa é o
caminho: a `0003` precisa aceitar os tickets que já existiam, dar a cada um a
primeira mensagem da conversa e continuar aplicável depois de uma volta. Por
isso ela roda em um banco só dela, criado e descartado pelo teste, em vez do
banco compartilhado pelo resto da suíte.
"""

from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from app.db.conexao import criar_engine
from tests.db.conftest import ALEMBIC_INI

BANCO = "atendimento_migracao"

# Tickets gravados no esquema anterior, antes da 0003.
TICKETS = (
    ("Ana Souza", "ana@exemplo.test", "Minha fatura veio em duplicidade."),
    ("Bruno Lima", "bruno@exemplo.test", "Não consigo entrar na minha conta."),
)
CHEGADA = datetime(2026, 11, 20, 9, 30, tzinfo=UTC)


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
def com_tickets_antigos(banco_da_migracao):
    """Deixa o banco na 0002, com os tickets que a 0003 vai encontrar."""
    config = _configuracao(banco_da_migracao.url.render_as_string(hide_password=False))
    command.upgrade(config, "0002")

    with banco_da_migracao.begin() as conexao:
        for nome, email, mensagem in TICKETS:
            conexao.execute(
                text(
                    "INSERT INTO tickets (nome, email, mensagem, criado_em,"
                    " proxima_tentativa_em) VALUES (:nome, :email, :mensagem,"
                    " :chegada, :chegada)"
                ),
                {"nome": nome, "email": email, "mensagem": mensagem, "chegada": CHEGADA},
            )
    return config


def _conversa(engine) -> list[tuple]:
    with engine.connect() as conexao:
        return list(
            conexao.execute(
                text(
                    "SELECT t.nome, t.canal, m.autor, m.texto, m.criado_em"
                    " FROM tickets t JOIN mensagens m ON m.ticket_id = t.id"
                    " ORDER BY t.id, m.id"
                )
            )
        )


def test_tickets_existentes_ganham_a_primeira_mensagem(
    banco_da_migracao, com_tickets_antigos
):
    command.upgrade(com_tickets_antigos, "head")

    assert _conversa(banco_da_migracao) == [
        (nome, "formulario", "cliente", mensagem, CHEGADA)
        for nome, _, mensagem in TICKETS
    ]
    with banco_da_migracao.connect() as conexao:
        emails = conexao.execute(text("SELECT email FROM tickets ORDER BY id")).scalars()
        assert list(emails) == [email for _, email, _ in TICKETS]


def test_a_volta_e_a_ida_de_novo_preservam_os_tickets_do_formulario(
    banco_da_migracao, com_tickets_antigos
):
    command.upgrade(com_tickets_antigos, "head")
    command.downgrade(com_tickets_antigos, "0002")

    assert "mensagens" not in inspect(banco_da_migracao).get_table_names()
    with banco_da_migracao.connect() as conexao:
        nomes = conexao.execute(text("SELECT nome FROM tickets ORDER BY id")).scalars()
        assert list(nomes) == [nome for nome, _, _ in TICKETS]

    command.upgrade(com_tickets_antigos, "head")

    assert _conversa(banco_da_migracao) == [
        (nome, "formulario", "cliente", mensagem, CHEGADA)
        for nome, _, mensagem in TICKETS
    ]


def test_a_volta_apaga_o_que_o_esquema_anterior_nao_comporta(
    banco_da_migracao, com_tickets_antigos
):
    """Um ticket do Telegram não cabe na 0002: ela exige e-mail e não tem chat."""
    command.upgrade(com_tickets_antigos, "head")
    with banco_da_migracao.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO tickets (nome, mensagem, canal, telegram_chat_id)"
                " VALUES ('Cliente do bot', 'Oi', 'telegram', 77)"
            )
        )

    command.downgrade(com_tickets_antigos, "0002")

    with banco_da_migracao.connect() as conexao:
        nomes = conexao.execute(text("SELECT nome FROM tickets ORDER BY id")).scalars()
        assert list(nomes) == [nome for nome, _, _ in TICKETS]
        # O e-mail voltou a ser obrigatório, então o esquema está mesmo na 0002.
        with pytest.raises(IntegrityError), banco_da_migracao.begin() as escrita:
            escrita.execute(
                text("INSERT INTO tickets (nome, mensagem) VALUES ('Sem e-mail', 'Oi')")
            )
