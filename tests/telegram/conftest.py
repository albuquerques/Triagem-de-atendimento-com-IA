from os import getenv
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session, sessionmaker

from app.db.conexao import criar_engine


@pytest.fixture(scope="session")
def banco_teste():
    url = getenv("DATABASE_TEST_URL")
    if not url:
        pytest.skip("Defina DATABASE_TEST_URL para rodar os testes PostgreSQL.")
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    banco = criar_engine(url)
    yield banco
    banco.dispose()


@pytest.fixture
def sessoes(banco_teste):
    with banco_teste.connect() as conexao, conexao.begin() as transacao:
        fabrica = sessionmaker(
            bind=conexao, class_=Session, join_transaction_mode="create_savepoint"
        )
        yield fabrica
        transacao.rollback()
