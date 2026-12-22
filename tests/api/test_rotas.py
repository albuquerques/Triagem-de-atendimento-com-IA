import pytest
from fastapi import FastAPI

from app.api import roteador
from app.main import app


@pytest.fixture
def app_sem_telas() -> FastAPI:
    """Só a API JSON, sem o build do React, para isolar as rotas do roteador."""
    app_isolado = FastAPI()
    app_isolado.include_router(roteador)
    return app_isolado


def test_saude_responde_json_sob_api(app_sem_telas, pedir):
    resposta = pedir(app_sem_telas, "/api/saude")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


@pytest.mark.parametrize("caminho", ["/saude", "/health"])
def test_o_roteador_nao_expoe_rotas_fora_do_prefixo(app_sem_telas, pedir, caminho):
    assert pedir(app_sem_telas, caminho).status_code == 404


def test_o_app_do_uvicorn_registra_a_api(pedir):
    """Garante a ligação feita em app/main.py, com build publicado ou não."""
    assert pedir(app, "/api/saude").json() == {"status": "ok"}


def test_sonda_de_infraestrutura_continua_em_json(pedir):
    """A sonda da v0.1 não pode virar tela quando o build está publicado."""
    resposta = pedir(app, "/health")

    assert resposta.status_code == 200
    assert resposta.headers["content-type"].startswith("application/json")
    assert resposta.json() == {"status": "ok"}
