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


@pytest.fixture
def app_sem_telas(tmp_path: Path) -> FastAPI:
    app = FastAPI()
    app.include_router(roteador)
    assert registrar_build_do_frontend(app, tmp_path / "sem-build") is False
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
    assert resposta.headers["content-type"].startswith("application/json")


def test_arquivo_ausente_do_build_nao_devolve_o_indice(app_com_telas, pedir):
    """Um asset que não existe falha como asset, sem virar tela."""
    resposta = pedir(app_com_telas, "/assets/ausente.js")

    assert resposta.status_code == 404
    assert resposta.headers["content-type"].startswith("application/json")


@pytest.mark.parametrize(
    "caminho",
    ["/api/inexistente", "/api/saude/", "/api", "/assets/ausente.js"],
)
def test_caminhos_da_api_respondem_igual_com_e_sem_build(
    app_com_telas, app_sem_telas, pedir, caminho
):
    """O build não pode mudar o comportamento das rotas da API."""
    com = pedir(app_com_telas, caminho)
    sem = pedir(app_sem_telas, caminho)

    assert com.status_code == sem.status_code
    assert com.headers.get("location") == sem.headers.get("location")
    assert not com.headers.get("content-type", "").startswith("text/html")


def test_sem_build_apenas_a_api_responde(app_sem_telas, pedir):
    assert pedir(app_sem_telas, "/api/saude").status_code == 200
    assert pedir(app_sem_telas, "/painel").status_code == 404


def test_build_configuravel_por_variavel(monkeypatch, tmp_path):
    monkeypatch.delenv("FRONTEND_BUILD", raising=False)

    assert diretorio_do_build() == BUILD_PADRAO

    monkeypatch.setenv("FRONTEND_BUILD", str(tmp_path))

    assert diretorio_do_build() == tmp_path.resolve()


@pytest.mark.parametrize("metodo", ["POST", "PUT", "PATCH", "DELETE"])
def test_tela_nao_atende_metodo_de_escrita(app_com_telas, requisitar, metodo):
    """Uma tela só responde a navegação: escrever nela é erro, não HTML."""
    resposta = requisitar(app_com_telas, metodo, "/painel/42")

    assert resposta.status_code == 405
    assert resposta.headers["content-type"].startswith("application/json")
    assert resposta.headers["allow"] == "GET, HEAD"


@pytest.mark.parametrize("metodo", ["GET", "HEAD"])
def test_tela_continua_atendendo_navegacao(app_com_telas, requisitar, metodo):
    resposta = requisitar(app_com_telas, metodo, "/painel/42")

    assert resposta.status_code == 200
    assert resposta.headers["content-type"].startswith("text/html")


def test_metodo_de_escrita_em_rota_da_api_segue_como_json(app_com_telas, requisitar):
    resposta = requisitar(app_com_telas, "POST", "/api/inexistente")

    assert resposta.status_code == 404
    assert resposta.headers["content-type"].startswith("application/json")
