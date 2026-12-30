"""O que a demonstração muda na API: o portão abre, a escrita fecha.

A recusa de escrita é enumerada **a partir dos roteadores**, e não de uma lista
escrita à mão, pelo mesmo motivo do teste do portão: numa demonstração pública,
uma rota nova que nascesse gravando seria um visitante escrevendo no banco que o
painel mostra.
"""

from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text

from app.api.roteadores import PREFIXO, aberto, painel
from app.config import Configuracao
from app.main import criar_app

DEMONSTRACAO = Configuracao(modo_demonstracao=True)
NORMAL = Configuracao()
TICKET = {
    "nome": "Cliente fictício",
    "email": "cliente@exemplo.com",
    "mensagem": "Mensagem fictícia enviada na demonstração.",
}
METODOS_QUE_ESCREVEM = {"POST", "PUT", "PATCH", "DELETE"}


def _escritas() -> list[tuple[str, str]]:
    """Toda rota que grava, dos dois roteadores, lida deles mesmos."""
    return [
        (metodo, f"{PREFIXO}{rota.path}")
        for roteador in (aberto, painel)
        for rota in roteador.routes
        for metodo in sorted(rota.methods or set())
        if metodo in METODOS_QUE_ESCREVEM
    ]


def _com_valores(caminho: str) -> str:
    return "/".join(
        "1" if parte.startswith("{") else parte for parte in caminho.split("/")
    )


class TestAEscritaRecusada:
    def test_toda_rota_que_grava_responde_403(self, montar_demonstracao, requisitar):
        app = montar_demonstracao(DEMONSTRACAO)
        escritas = _escritas()
        assert escritas, "o teste precisa enxergar as rotas que gravam"

        respostas = {
            (metodo, caminho): requisitar(
                app, metodo, _com_valores(caminho), json={}
            ).status_code
            for metodo, caminho in escritas
        }

        assert set(respostas.values()) == {HTTPStatus.FORBIDDEN}

    def test_o_formulario_publico_tambem_e_recusado(
        self, montar_demonstracao, enviar, sessao
    ):
        """É por ele que entraria dado real de quem visita a demonstração."""
        app = montar_demonstracao(DEMONSTRACAO)

        resposta = enviar(app, "/api/tickets", json=TICKET)

        assert resposta.status_code == HTTPStatus.FORBIDDEN
        assert "demonstração" in resposta.json()["detail"]
        assert sessao.scalar(text("select count(*) from tickets")) == 0

    def test_a_recusa_vale_sem_origin_e_sem_sessao(
        self, montar_demonstracao, requisitar
    ):
        """Nada de deixar passar por um caminho que não é o do portão."""
        app = montar_demonstracao(DEMONSTRACAO)

        resposta = requisitar(app, "POST", "/api/tickets", json=TICKET, origem=None)

        assert resposta.status_code == HTTPStatus.FORBIDDEN


class TestOPainelSemLogin:
    def test_as_rotas_do_painel_respondem_sem_sessao(self, montar_demonstracao, pedir):
        app = montar_demonstracao(DEMONSTRACAO)

        for caminho in ("/api/tickets", "/api/contagens", "/api/artigos"):
            assert pedir(app, caminho).status_code == HTTPStatus.OK

    def test_a_sessao_devolve_o_visitante_ficticio(self, montar_demonstracao, pedir):
        app = montar_demonstracao(DEMONSTRACAO)

        resposta = pedir(app, "/api/sessao")

        assert resposta.status_code == HTTPStatus.OK
        assert resposta.json() == {"usuario": "visitante.da.demonstracao"}

    def test_fora_da_demonstracao_nada_muda(
        self, montar_demonstracao, pedir, enviar, sessao
    ):
        """O desvio é só da demonstração: sem ela, o portão e a escrita voltam."""
        app = montar_demonstracao(NORMAL)

        assert pedir(app, "/api/tickets").status_code == HTTPStatus.UNAUTHORIZED
        assert (
            enviar(app, "/api/tickets", json=TICKET).status_code == HTTPStatus.CREATED
        )


class TestOAvisoParaATela:
    @pytest.mark.parametrize(
        ("configuracao", "esperado"), [(DEMONSTRACAO, True), (NORMAL, False)]
    )
    def test_ambiente_diz_se_e_demonstracao(
        self, montar_demonstracao, pedir, configuracao, esperado
    ):
        app = montar_demonstracao(configuracao)

        resposta = pedir(app, "/api/ambiente")

        assert resposta.status_code == HTTPStatus.OK
        assert resposta.json() == {"demonstracao": esperado}

    def test_o_aviso_é_aberto_porque_a_entrada_precisa_dele(
        self, montar_demonstracao, pedir
    ):
        """A tela de entrada e o formulário existem antes de haver sessão."""
        app = montar_demonstracao(NORMAL)

        assert pedir(app, "/api/ambiente").status_code == HTTPStatus.OK


class TestATravaDaSubida:
    """Sem a trava, `MODO_DEMONSTRACAO` ligado por engano abriria o painel real."""

    def test_sem_a_variavel_o_processo_nao_sobe(self, monkeypatch):
        monkeypatch.delenv("DEMONSTRACAO_DATABASE_URL", raising=False)

        with pytest.raises(ValueError, match="DEMONSTRACAO_DATABASE_URL é obrigatória"):
            criar_app(DEMONSTRACAO)

    def test_apontando_para_o_banco_real_o_processo_nao_sobe(
        self, monkeypatch, bancos_de_teste
    ):
        """O banco real não termina em `_demonstracao`, e é isso que o pega."""
        real, _demo = bancos_de_teste
        monkeypatch.setenv("DATABASE_URL", real)
        monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", real)
        app = criar_app(DEMONSTRACAO)

        with (
            pytest.raises(ValueError, match="deve terminar em _demonstracao"),
            TestClient(app),
        ):
            pass

    def test_o_mesmo_banco_escrito_de_outro_jeito_tambem_nao_sobe(
        self, monkeypatch, bancos_de_teste
    ):
        """A grafia da URL não decide nada: quem decide é a identidade do banco."""
        _real, demo = bancos_de_teste
        monkeypatch.setenv(
            "DATABASE_URL",
            make_url(demo).set(host="127.0.0.1").render_as_string(hide_password=False),
        )
        monkeypatch.setenv(
            "DEMONSTRACAO_DATABASE_URL",
            make_url(demo).set(host="localhost").render_as_string(hide_password=False),
        )
        app = criar_app(DEMONSTRACAO)

        with (
            pytest.raises(ValueError, match="mesmo banco de DATABASE_URL"),
            TestClient(app),
        ):
            pass

    def test_com_banco_proprio_o_processo_sobe(self, monkeypatch, bancos_de_teste):
        real, demo = bancos_de_teste
        monkeypatch.setenv("DATABASE_URL", real)
        monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", demo)
        app = criar_app(DEMONSTRACAO)

        with TestClient(app) as cliente:
            assert cliente.get("/api/ambiente").json() == {"demonstracao": True}
            assert cliente.post("/api/tickets", json=TICKET).status_code == 403
