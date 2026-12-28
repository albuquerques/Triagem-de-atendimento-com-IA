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
    with banco_teste.connect() as conexao, conexao.begin() as transacao:
        with Session(bind=conexao, join_transaction_mode="create_savepoint") as sessao:
            yield sessao
        transacao.rollback()
