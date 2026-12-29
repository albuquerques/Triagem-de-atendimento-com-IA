"""Banco de teste para a busca e para a carga das regras.

As fixtures repetem as de `tests/db` para manter cada pacote de testes dentro do
escopo do seu terminal. Aplicar as migrações duas vezes na mesma sessão do
Pytest não tem efeito: a segunda já encontra o esquema em head.
"""

from os import getenv
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

from app.db.conexao import criar_engine

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


@pytest.fixture(scope="session")
def banco_teste():
    url = getenv("DATABASE_TEST_URL")
    if not url:
        pytest.skip("Defina DATABASE_TEST_URL para rodar os testes PostgreSQL.")

    config = Config(str(ALEMBIC_INI))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")

    engine = criar_engine(url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def sessao(banco_teste):
    """Cada teste escreve e volta atrás, para não deixar artigo para o seguinte."""
    with banco_teste.connect() as conexao, conexao.begin() as transacao:
        with Session(bind=conexao, join_transaction_mode="create_savepoint") as sessao:
            yield sessao
        transacao.rollback()
