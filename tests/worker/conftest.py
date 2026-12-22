from datetime import UTC, datetime
from os import getenv
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db.conexao import criar_engine
from app.db.modelos import Ticket

AGORA = datetime(2026, 1, 1, tzinfo=UTC)
MENSAGEM = "Preciso de ajuda"


@pytest.fixture
def banco_worker():
    url = getenv("DATABASE_TEST_URL")
    if not url:
        pytest.skip("Defina DATABASE_TEST_URL para rodar os testes PostgreSQL.")

    esquema = f"teste_worker_{uuid4().hex}"
    url_base = make_url(url)
    opcoes = (
        *url_base.normalized_query.get("options", ()),
        f"-c search_path={esquema} -c lock_timeout=2000",
    )
    url_worker = url_base.update_query_dict({"options": " ".join(opcoes)})
    banco_base = criar_engine(url)
    try:
        with banco_base.begin() as conexao:
            conexao.execute(CreateSchema(esquema))
        try:
            config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
            config.attributes["database_url"] = url_worker
            command.upgrade(config, "head")
            banco = criar_engine(url_worker)
            try:
                yield banco
            finally:
                banco.dispose()
        finally:
            with banco_base.begin() as conexao:
                conexao.execute(DropSchema(esquema, cascade=True))
    finally:
        banco_base.dispose()


@pytest.fixture
def sessoes(banco_worker):
    return sessionmaker(banco_worker)


@pytest.fixture
def criar_ticket(sessoes):
    def criar():
        with sessoes.begin() as sessao:
            ticket = Ticket(
                nome="Cliente fictício",
                email="cliente@example.test",
                mensagem=MENSAGEM,
                proxima_tentativa_em=AGORA,
            )
            sessao.add(ticket)
            sessao.flush()
            return ticket.id

    return criar
