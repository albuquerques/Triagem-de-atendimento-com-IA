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
from app.api.acesso import exigir_sessao, registrar_cache_do_painel
from app.api.dependencias import obter_sessao
from app.api.erros import registrar_erros_de_validacao
from app.config import Configuracao
from app.db.conexao import criar_engine
from app.db.modelos import Usuario

RAIZ = Path(__file__).resolve().parents[2]

# O `Origin` que o navegador manda em desenvolvimento: o Vite encaminha `/api`
# com `changeOrigin: false`, então quem chega ao FastAPI é o servidor dele. Os
# atalhos o mandam por padrão, para a conferência de `Origin` continuar valendo
# em todo teste que escreve, em vez de ficar desligada fora do teste dela.
ORIGEM_PADRAO = "http://localhost:5173"


def _requisitar(
    app: FastAPI,
    metodo: str,
    caminho: str,
    *,
    cookies: dict[str, str] | None = None,
    **kwargs: Any,
) -> Response:
    """Uma requisição no app ASGI, sem subir servidor.

    O cookie vai no cliente, e não no pedido: é onde o navegador o guarda, e é
    o que o httpx pede desde que avisar o contrário virou aviso de descontinuado.
    """

    async def chamar() -> Response:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://teste", cookies=cookies
        ) as cliente:
            return await cliente.request(metodo, caminho, **kwargs)

    return run(chamar())


def _com_origem(origem: str | None, kwargs: dict[str, Any]) -> dict[str, Any]:
    """Põe o `Origin` padrão, a menos que o teste peça outro ou nenhum.

    Aceita também uma **lista de pares**, que é como se manda o mesmo cabeçalho
    repetido: um dicionário guardaria só a última ocorrência, e é justamente a
    repetição que alguns testes precisam mandar.
    """
    recebidos = kwargs.pop("headers", None)

    if isinstance(recebidos, list):
        cabecalhos: Any = list(recebidos)
        if origem is not None and not any(
            nome.lower() == "origin" for nome, _ in cabecalhos
        ):
            cabecalhos.append(("Origin", origem))
    else:
        cabecalhos = dict(recebidos or {})
        if origem is not None:
            cabecalhos.setdefault("Origin", origem)

    return {**kwargs, "headers": cabecalhos}


@pytest.fixture
def requisitar():
    """Devolve uma função síncrona que faz uma requisição no app ASGI informado."""

    def fazer(
        app: FastAPI,
        metodo: str,
        caminho: str,
        *,
        origem: str | None = ORIGEM_PADRAO,
        **kwargs: Any,
    ) -> Response:
        return _requisitar(app, metodo, caminho, **_com_origem(origem, kwargs))

    return fazer


@pytest.fixture
def pedir():
    """Atalho para GET, o verbo da maior parte dos testes."""

    def fazer_get(
        app: FastAPI, caminho: str, *, origem: str | None = ORIGEM_PADRAO, **kwargs: Any
    ) -> Response:
        return _requisitar(app, "GET", caminho, **_com_origem(origem, kwargs))

    return fazer_get


@pytest.fixture
def enviar():
    """Atalho para POST com corpo JSON."""

    def fazer_post(
        app: FastAPI, caminho: str, *, origem: str | None = ORIGEM_PADRAO, **kwargs: Any
    ) -> Response:
        return _requisitar(app, "POST", caminho, **_com_origem(origem, kwargs))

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


ATENDENTE = "atendente de teste"


def montar_api(sessao: Session, configuracao: Configuracao | None = None) -> FastAPI:
    """Só a API JSON, sem o build do React, ligada ao banco de teste.

    O `Cache-Control` do painel entra aqui porque ele é do app, e não do
    roteador: é um middleware, como em `app/main.py`.
    """
    app_isolado = FastAPI()
    app_isolado.state.configuracao = configuracao or Configuracao()
    registrar_erros_de_validacao(app_isolado)
    registrar_cache_do_painel(app_isolado)
    app_isolado.include_router(roteador)
    app_isolado.dependency_overrides[obter_sessao] = lambda: sessao
    return app_isolado


@pytest.fixture
def app_da_api(sessao: Session) -> FastAPI:
    """O app dos testes que **não** são sobre acesso: a sessão já está dada.

    O portão continua montado no roteador; o que esta fixture troca é só quem
    responde por ele, para o teste do artigo falar de artigo e o do ticket falar
    de ticket. Quem cobra o portão de verdade é `test_sessao.py`, que monta a
    API sem substituição nenhuma e **enumera as rotas a partir do roteador** —
    assim uma rota nova nasce conferida ali, e não esquecida aqui.
    """
    app_isolado = montar_api(sessao)
    app_isolado.dependency_overrides[exigir_sessao] = lambda: Usuario(nome=ATENDENTE)
    return app_isolado


@pytest.fixture
def api_sem_atalho(sessao: Session) -> FastAPI:
    """A API inteira, com o portão da sessão e a conferência de `Origin` valendo."""
    return montar_api(sessao)


@pytest.fixture
def montar_api_com(sessao: Session):
    """A mesma API, montada para outro ambiente: publicado, outro teto, proxy."""

    def montar(configuracao: Configuracao) -> FastAPI:
        return montar_api(sessao, configuracao)

    return montar


@pytest.fixture
def origem_do_vite() -> str:
    """O `Origin` que os atalhos mandam por padrão."""
    return ORIGEM_PADRAO
