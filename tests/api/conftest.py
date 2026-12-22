"""Apoio para exercitar a API sem subir um servidor HTTP."""

from asyncio import run
from os import getenv
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient, Response
from sqlalchemy.orm import Session

from app.api import roteador
from app.api.dependencias import obter_sessao
from app.api.erros import registrar_erros_de_validacao
from app.db.conexao import criar_engine

RAIZ = Path(__file__).resolve().parents[2]


def _requisitar(app: FastAPI, metodo: str, caminho: str, **kwargs: Any) -> Response:
    async def chamar() -> Response:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://teste"
        ) as cliente:
            return await cliente.request(metodo, caminho, **kwargs)

    return run(chamar())


@pytest.fixture
def requisitar():
    """Devolve uma função síncrona que faz uma requisição no app ASGI informado."""
    return _requisitar


@pytest.fixture
def pedir():
    """Atalho para GET, o verbo da maior parte dos testes."""

    def fazer_get(app: FastAPI, caminho: str, **kwargs: Any) -> Response:
        return _requisitar(app, "GET", caminho, **kwargs)

    return fazer_get


@pytest.fixture
def enviar():
    """Atalho para POST com corpo JSON."""

    def fazer_post(app: FastAPI, caminho: str, **kwargs: Any) -> Response:
        return _requisitar(app, "POST", caminho, **kwargs)

    return fazer_post


# As fixtures de banco repetem as de tests/db para manter cada pacote de testes
# dentro do escopo do seu terminal. Aplicar as migrações duas vezes na mesma
# sessão do Pytest não tem efeito, porque a segunda já encontra o esquema em head.
@pytest.fixture(scope="session")
def banco_teste():
    url = getenv("DATABASE_TEST_URL")
    if not url:
        pytest.skip("Defina DATABASE_TEST_URL para rodar os testes PostgreSQL.")

    config = Config(str(RAIZ / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")

    engine = criar_engine(url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def sessao(banco_teste):
    """A rota confirma com commit; o savepoint deixa a transação externa voltar atrás."""
    with banco_teste.connect() as conexao, conexao.begin() as transacao:
        with Session(bind=conexao, join_transaction_mode="create_savepoint") as sessao:
            yield sessao
        transacao.rollback()


@pytest.fixture
def app_da_api(sessao: Session) -> FastAPI:
    """Só a API JSON, sem o build do React, ligada ao banco de teste."""
    app_isolado = FastAPI()
    registrar_erros_de_validacao(app_isolado)
    app_isolado.include_router(roteador)
    app_isolado.dependency_overrides[obter_sessao] = lambda: sessao
    return app_isolado
