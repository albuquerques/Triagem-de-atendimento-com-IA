"""Bancos de apoio aos testes da demonstração.

O banco da demonstração é criado de verdade, com nome terminando em
`_demonstracao`, porque é exatamente isso que a trava confere — um banco de
mentira não exercitaria a conferência que importa.
"""

from os import getenv
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import create_engine, make_url, text

from app.demonstracao.api import registrar_recusa_de_escrita
from tests.api.conftest import (  # noqa: F401  (fixtures reaproveitadas)
    banco_teste,
    enviar,
    montar_api,
    pedir,
    requisitar,
    sessao,
)


def _migrar(url):
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")


@pytest.fixture(scope="module")
def bancos_de_teste():
    real = getenv("DATABASE_TEST_URL")
    if not real:
        pytest.skip("Defina DATABASE_TEST_URL para rodar os testes PostgreSQL.")
    base = make_url(real)
    assert "teste" in base.database, "Use apenas o banco de teste deste worktree."
    nome_demo = f"teste_{uuid4().hex[:12]}_demonstracao"
    demo = base.set(database=nome_demo).render_as_string(hide_password=False)
    admin = create_engine(real, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conexao:
            conexao.execute(text(f'CREATE DATABASE "{nome_demo}"'))
        _migrar(real)
        _migrar(demo)
        yield real, demo
    finally:
        with admin.connect() as conexao:
            conexao.execute(text(f'DROP DATABASE IF EXISTS "{nome_demo}"'))
        admin.dispose()




@pytest.fixture
def banco_alheio():
    """Um banco vazio com nome que a trava recusa, e que ninguém migrou.

    É o espelho de `bancos_de_teste`: aqui o que importa é o banco **não** ser
    de demonstração. Serve para provar que a subida confere a identidade antes
    de escrever — se a migração rodasse primeiro, este banco sairia do teste com
    o esquema inteiro criado, que foi o defeito.
    """
    real = getenv("DATABASE_TEST_URL")
    if not real:
        pytest.skip("Defina DATABASE_TEST_URL para rodar os testes PostgreSQL.")
    base = make_url(real)
    assert "teste" in base.database, "Use apenas o banco de teste deste worktree."
    nome = f"teste_{uuid4().hex[:12]}_alheio"
    admin = create_engine(real, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conexao:
            conexao.execute(text(f'CREATE DATABASE "{nome}"'))
        yield base.set(database=nome).render_as_string(hide_password=False)
    finally:
        with admin.connect() as conexao:
            conexao.execute(text(f'DROP DATABASE IF EXISTS "{nome}"'))
        admin.dispose()


@pytest.fixture
def montar_demonstracao(sessao):  # noqa: F811
    """A API da demonstração: o portão aberto e a recusa de escrita no lugar."""

    def montar(configuracao) -> FastAPI:
        app = montar_api(sessao, configuracao)
        if configuracao.modo_demonstracao:
            registrar_recusa_de_escrita(app)
        return app

    return montar
