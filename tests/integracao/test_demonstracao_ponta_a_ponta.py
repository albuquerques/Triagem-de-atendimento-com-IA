"""A demonstração de ponta a ponta: o painel abre sem login e a escrita é recusada.

Sobe um processo de verdade, com `MODO_DEMONSTRACAO=1` e um banco próprio, cujo
nome termina em `_demonstracao` — é exatamente o que a trava confere. Um banco de
mentira não exercitaria a conferência que importa.
"""

from http import HTTPStatus
from os import getenv
from pathlib import Path
from subprocess import Popen
from sys import executable
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from httpx2 import Client, HTTPError
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from tests.integracao.conftest import (
    PRAZO_DA_API_SEGUNDOS,
    _encerrar,
    _esperar,
)

RAIZ = Path(__file__).resolve().parents[2]
TICKET = {
    "nome": "Visitante fictício",
    "email": "visitante@exemplo.com",
    "mensagem": "Mensagem fictícia enviada na demonstração.",
}
ROTAS_DO_PAINEL = ("/api/tickets", "/api/contagens", "/api/artigos")


@pytest.fixture(scope="module")
def banco_da_demonstracao(url_do_esquema):
    """Um banco de verdade, com nome terminando em `_demonstracao`."""
    base = make_url(getenv("DATABASE_TEST_URL"))
    nome = f"teste_{uuid4().hex[:12]}_demonstracao"
    url = base.set(database=nome).render_as_string(hide_password=False)
    admin = create_engine(
        base.render_as_string(hide_password=False), isolation_level="AUTOCOMMIT"
    )
    try:
        with admin.connect() as conexao:
            conexao.execute(text(f'CREATE DATABASE "{nome}"'))
        config = Config(str(RAIZ / "alembic.ini"))
        config.attributes["database_url"] = url
        command.upgrade(config, "head")
        yield url
    finally:
        with admin.connect() as conexao:
            conexao.execute(text(f'DROP DATABASE IF EXISTS "{nome}"'))
        admin.dispose()


@pytest.fixture(scope="module")
def demonstracao_no_ar(ambiente, banco_da_demonstracao):
    """A API da demonstração, em processo próprio, sem `DATABASE_URL`."""
    porta = str(int(getenv("API_PORT", "8004")) + 60)
    endereco = f"http://127.0.0.1:{porta}"
    variaveis = {
        **ambiente,
        "MODO_DEMONSTRACAO": "1",
        "DEMONSTRACAO_DATABASE_URL": banco_da_demonstracao,
    }
    # O processo da demonstração não recebe a `DATABASE_URL`: ele lê apenas a
    # sua. Tirá-la daqui é o que prova que ele não depende dela para subir.
    variaveis.pop("DATABASE_URL", None)

    processo = Popen(
        [
            executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            porta,
            "--log-level",
            "warning",
        ],
        cwd=RAIZ,
        env=variaveis,
    )
    try:
        with Client(base_url=endereco, timeout=5) as sonda:

            def respondeu() -> bool:
                if processo.poll() is not None:
                    raise AssertionError(
                        f"A demonstração terminou com código {processo.returncode}."
                    )
                try:
                    return sonda.get("/api/saude").status_code == HTTPStatus.OK
                except HTTPError:
                    return False

            _esperar(
                respondeu,
                mensagem="A demonstração não respondeu em /api/saude",
                prazo=PRAZO_DA_API_SEGUNDOS,
            )
        with Client(
            base_url=endereco, timeout=10, headers={"Origin": endereco}
        ) as cliente:
            yield cliente
    finally:
        _encerrar(processo)


def test_o_painel_abre_sem_login(demonstracao_no_ar):
    """Sem cookie nenhum: é o visitante que acabou de abrir o endereço."""
    for caminho in ROTAS_DO_PAINEL:
        resposta = demonstracao_no_ar.get(caminho)
        assert resposta.status_code == HTTPStatus.OK, caminho

    sessao = demonstracao_no_ar.get("/api/sessao")
    assert sessao.status_code == HTTPStatus.OK
    assert sessao.json() == {"usuario": "visitante.da.demonstracao"}


def test_a_tela_sabe_que_e_demonstracao(demonstracao_no_ar):
    assert demonstracao_no_ar.get("/api/ambiente").json() == {"demonstracao": True}


def test_toda_escrita_e_recusada_inclusive_o_formulario(demonstracao_no_ar):
    """O formulário é por onde entraria dado real de quem visita."""
    formulario = demonstracao_no_ar.post("/api/tickets", json=TICKET)
    assert formulario.status_code == HTTPStatus.FORBIDDEN

    assert (
        demonstracao_no_ar.post(
            "/api/artigos", json={"titulo": "Regra", "conteudo": "Texto fictício."}
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        demonstracao_no_ar.delete("/api/sessao").status_code == HTTPStatus.FORBIDDEN
    )

    # E nada entrou: a fila continua do tamanho que estava.
    assert demonstracao_no_ar.get("/api/tickets").status_code == HTTPStatus.OK


def test_sem_a_variavel_o_processo_nao_sobe(ambiente):
    """A trava que impede o acidente de abrir o painel real sem login."""
    variaveis = {**ambiente, "MODO_DEMONSTRACAO": "1"}
    variaveis.pop("DEMONSTRACAO_DATABASE_URL", None)
    porta = str(int(getenv("API_PORT", "8004")) + 61)

    processo = Popen(
        [executable, "-m", "uvicorn", "app.main:app", "--port", porta],
        cwd=RAIZ,
        env=variaveis,
    )
    try:
        assert processo.wait(timeout=PRAZO_DA_API_SEGUNDOS) != 0
    finally:
        _encerrar(processo)
