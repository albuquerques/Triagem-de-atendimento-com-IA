from pathlib import Path

import pytest
from fastapi import FastAPI

from app.api import roteador
from app.api.estaticos import (
    BUILD_PADRAO,
    diretorio_do_build,
    registrar_build_do_frontend,
)


@pytest.fixture
def build(tmp_path: Path) -> Path:
    (tmp_path / "index.html").write_text("<!doctype html><title>telas</title>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "painel.js").write_text("console.log('painel')")
    return tmp_path


@pytest.fixture
def app_com_telas(build: Path) -> FastAPI:
    app = FastAPI()
    app.include_router(roteador)
    assert registrar_build_do_frontend(app, build) is True
    return app


def test_serve_as_telas_no_mesmo_endereco_da_api(app_com_telas, pedir):
    assert pedir(app_com_telas, "/api/saude").json() == {"status": "ok"}
    assert "<title>telas</title>" in pedir(app_com_telas, "/").text


@pytest.mark.parametrize("caminho", ["/painel", "/painel/42"])
def test_rotas_do_react_caem_no_indice(app_com_telas, pedir, caminho):
    resposta = pedir(app_com_telas, caminho)

    assert resposta.status_code == 200
    assert "<title>telas</title>" in resposta.text


def test_entrega_os_arquivos_do_build(app_com_telas, pedir):
    resposta = pedir(app_com_telas, "/assets/painel.js")

    assert resposta.status_code == 200
    assert "painel" in resposta.text


def test_rota_desconhecida_da_api_nao_devolve_telas(app_com_telas, pedir):
    resposta = pedir(app_com_telas, "/api/inexistente")

    assert resposta.status_code == 404
    assert resposta.json() == {"detail": "Rota não encontrada."}


def test_sem_build_apenas_a_api_responde(tmp_path, pedir):
    app = FastAPI()
    app.include_router(roteador)

    assert registrar_build_do_frontend(app, tmp_path / "sem-build") is False
    assert pedir(app, "/api/saude").status_code == 200
    assert pedir(app, "/painel").status_code == 404


def test_build_configuravel_por_variavel(monkeypatch, tmp_path):
    monkeypatch.delenv("FRONTEND_BUILD", raising=False)

    assert diretorio_do_build() == BUILD_PADRAO

    monkeypatch.setenv("FRONTEND_BUILD", str(tmp_path))

    assert diretorio_do_build() == tmp_path.resolve()
