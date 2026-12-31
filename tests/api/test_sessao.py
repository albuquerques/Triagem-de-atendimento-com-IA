"""Login na API e painel protegido: o portão, o cookie e os limites.

O que estes testes guardam, acima de tudo, é que **o servidor decide**. A tela
pode esconder um botão, mas é aqui que a rota recusa — e a recusa não pode
depender de alguém ter lembrado de pedir sessão na rota nova. Por isso o teste
do portão **enumera as rotas a partir do próprio roteador**: uma rota nova entra
na conta sozinha.

Nada aqui usa IA nem rede. A senha é fictícia e o hash dela é derivado uma vez
por sessão de teste, porque cada `scrypt` custa os 32 MiB de propósito.
"""

from asyncio import gather, run
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import pytest
from fastapi import APIRouter, FastAPI
from httpx2 import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.api import roteador
from app.api.acesso import NOME_DO_COOKIE, registrar_cache_do_painel
from app.api.dependencias import criar_fabrica_de_sessoes
from app.api.erros import registrar_erros_de_validacao
from app.api.roteadores import PREFIXO, aberto, painel
from app.api.sessao import CREDENCIAL_RECUSADA
from app.autenticacao import senha as modulo_da_senha
from app.autenticacao.senha import MuitasVerificacoes, gerar_hash
from app.autenticacao.sessoes import hash_do_token
from app.config import Configuracao
from app.db.modelos import LimiteDeAcesso, Sessao, Usuario
from app.main import criar_app

NOME = "ricardo"
SENHA = "senha-ficticia-123"
OUTRO_NOME = "equipe"
PUBLICADO = Configuracao(
    ambiente="publicado", origens_permitidas="https://encaminha.exemplo"
)

# As três rotas que vivem sem sessão, por contrato. Esta lista é escrita à mão
# de propósito, e é a única: deixar uma rota aberta tem de ser uma decisão. As
# protegidas saem do roteador, para uma rota nova nascer conferida.
ABERTAS = {
    ("GET", "/api/saude"),
    ("POST", "/api/tickets"),
    ("POST", "/api/sessao"),
    # Aberta de propósito: diz só se este processo é a demonstração, e a tela
    # precisa disso no formulário público e na entrada, que existem antes de
    # haver sessão. Não conta nada além desse sim ou não.
    ("GET", "/api/ambiente"),
}

TICKET = {
    "nome": "Cliente fictício",
    "email": "cliente@exemplo.com",
    "mensagem": "Minha fatura veio com valor errado.",
}


@pytest.fixture(scope="session")
def hash_da_senha() -> str:
    """Um `scrypt` de verdade, derivado uma vez só: cada um custa 32 MiB."""
    return gerar_hash(SENHA)


@pytest.fixture
def usuario(sessao, hash_da_senha) -> Usuario:
    pessoa = Usuario(nome=NOME, senha_hash=hash_da_senha)
    sessao.add(pessoa)
    sessao.flush()
    return pessoa


@pytest.fixture
def api(api_sem_atalho: FastAPI) -> FastAPI:
    """A API inteira, com o portão valendo. O nome curto é usado em todo lugar."""
    return api_sem_atalho


@pytest.fixture
def publicada(montar_api_com) -> FastAPI:
    """A mesma API com `AMBIENTE=publicado` e uma lista de origens de verdade."""
    return montar_api_com(PUBLICADO)


def entrar(enviar, api, *, nome: str = NOME, chave: str = SENHA, **kwargs):
    return enviar(api, "/api/sessao", json={"usuario": nome, "senha": chave}, **kwargs)


@pytest.fixture
def cookie(api, usuario, enviar) -> dict[str, str]:
    """Uma sessão aberta pelo caminho de verdade: pela rota de login."""
    resposta = entrar(enviar, api)
    assert resposta.status_code == HTTPStatus.OK
    return {NOME_DO_COOKIE: resposta.cookies[NOME_DO_COOKIE]}


@pytest.fixture
def contar_derivacoes(monkeypatch):
    """Conta quantos `scrypt` de verdade a API mandou calcular."""
    derivar = modulo_da_senha._derivar
    chamadas = []

    def contando(*argumentos):
        chamadas.append(argumentos)
        return derivar(*argumentos)

    monkeypatch.setattr(modulo_da_senha, "_derivar", contando)
    return lambda: len(chamadas)


@pytest.fixture
def semaforo_cheio(monkeypatch):
    """O semáforo das duas verificações cheio, sem precisar de concorrência."""

    def ocupado(*_argumentos):
        raise MuitasVerificacoes("cheio")

    monkeypatch.setattr("app.api.sessao.conferir", ocupado)


def rotas_de(roteador: APIRouter) -> list[tuple[str, str]]:
    """As rotas de um roteador, como (método, caminho), lidas dele mesmo.

    É daqui que sai a lista das rotas protegidas: do roteador, e não de uma
    lista escrita à mão. Uma rota nova entra na conta sem ninguém a acrescentar
    aqui — que é o ponto.
    """
    return [
        (metodo, f"{PREFIXO}{rota.path}")
        for rota in roteador.routes
        for metodo in sorted(rota.methods or set())
        if metodo not in {"HEAD", "OPTIONS"}
    ]


def _com_valores(caminho: str) -> str:
    """Troca `{ticket_id}` e companhia por um número: o 404 viria depois do 401."""
    return "/".join(
        "1" if parte.startswith("{") else parte for parte in caminho.split("/")
    )


class TestOPortao:
    """Sem sessão válida, 401 — em toda rota do painel, sem exceção."""

    def test_so_estas_rotas_ficam_abertas(self):
        # Uma rota nova no roteador aberto quebra este teste, e a decisão de
        # deixá-la sem sessão volta para quem a escreveu.
        assert set(rotas_de(aberto)) == ABERTAS
        assert len(rotas_de(painel)) >= 15

    def test_toda_rota_do_painel_responde_401_sem_sessao(self, api, requisitar):
        recusadas = {
            (metodo, caminho): requisitar(
                api, metodo, _com_valores(caminho), json={}
            ).status_code
            for metodo, caminho in rotas_de(painel)
        }

        assert recusadas
        assert recusadas == dict.fromkeys(recusadas, HTTPStatus.UNAUTHORIZED)

    def test_o_401_do_painel_nao_fica_no_cache(self, api, pedir):
        resposta = pedir(api, "/api/tickets")

        assert resposta.status_code == HTTPStatus.UNAUTHORIZED
        assert resposta.headers["cache-control"] == "no-store"

    def test_as_rotas_do_painel_respondem_com_sessao(self, api, pedir, cookie):
        resposta = pedir(api, "/api/tickets", cookies=cookie)

        assert resposta.status_code == HTTPStatus.OK
        # As respostas do painel trazem dado de cliente: sem isto elas ficariam
        # no cache do navegador depois de alguém sair, e a tela seguinte abriria
        # a fila de quem saiu.
        assert resposta.headers["cache-control"] == "no-store"

    def test_a_sonda_e_o_formulario_publico_seguem_abertos(self, api, pedir, enviar):
        assert pedir(api, "/api/saude").status_code == HTTPStatus.OK

        criado = enviar(api, "/api/tickets", json=TICKET)

        assert criado.status_code == HTTPStatus.CREATED
        # O formulário público não precisa do `no-store` do painel.
        assert "cache-control" not in criado.headers

    def test_a_sonda_de_infraestrutura_segue_aberta(self, pedir):
        assert pedir(criar_app(Configuracao()), "/health").status_code == HTTPStatus.OK


class TestOrigin:
    """A segunda tranca: toda escrita precisa de um `Origin` da lista."""

    def test_toda_escrita_da_api_recusa_sem_origin(self, api, requisitar, cookie):
        # Toda `POST`, `PUT` e `DELETE`, sem exceção: as do painel e as duas
        # abertas. O login e o formulário público não pedem sessão, mas pedem
        # origem — no formulário ela é o freio contra despejo de ticket a partir
        # de página alheia, que o limite por IP alcança mal.
        escritas = [
            (metodo, caminho)
            for metodo, caminho in rotas_de(aberto) + rotas_de(painel)
            if metodo != "GET"
        ]
        recusadas = {
            (metodo, caminho): requisitar(
                api,
                metodo,
                _com_valores(caminho),
                json={},
                cookies=cookie,
                origem=None,
            ).status_code
            for metodo, caminho in escritas
        }

        assert escritas
        # Mesmo com sessão válida: é disso que se trata.
        assert recusadas == dict.fromkeys(recusadas, HTTPStatus.FORBIDDEN)

    def test_origin_de_outro_site_tambem_recusa(self, api, requisitar, cookie):
        resposta = requisitar(
            api, "DELETE", "/api/sessao", cookies=cookie, origem="https://outro.site"
        )

        assert resposta.status_code == HTTPStatus.FORBIDDEN

    def test_o_origin_do_vite_e_aceito_no_ambiente_local(self, api, usuario, enviar):
        # O Vite encaminha `/api` com `changeOrigin: false`, então é o endereço
        # dele que chega. Sem isto, todo login local responderia 403 e pareceria
        # defeito da tela.
        resposta = entrar(enviar, api, origem="http://localhost:5278")

        assert resposta.status_code == HTTPStatus.OK

    def test_publicado_aceita_so_o_que_esta_na_lista(self, publicada, usuario, enviar):
        de_fora = entrar(enviar, publicada, origem="http://localhost:5278")
        da_lista = entrar(enviar, publicada, origem="https://encaminha.exemplo")

        assert de_fora.status_code == HTTPStatus.FORBIDDEN
        assert da_lista.status_code == HTTPStatus.OK

    def test_o_formulario_publico_pede_origem_mas_nao_sessao(self, api, enviar):
        # O freio não pode virar login: o formulário é a porta aberta, e é por
        # este teste que o dia em que ela fechar aparece.
        com_origem = enviar(api, "/api/tickets", json=TICKET)
        sem_origem = enviar(api, "/api/tickets", json=TICKET, origem=None)

        assert com_origem.status_code == HTTPStatus.CREATED
        assert sem_origem.status_code == HTTPStatus.FORBIDDEN

    def test_a_leitura_passa_sem_origin(self, api, pedir, cookie):
        # O que se barra é o efeito de um pedido forjado, não a consulta.
        resposta = pedir(api, "/api/sessao", cookies=cookie, origem=None)

        assert resposta.status_code == HTTPStatus.OK


DOCUMENTACAO = ["/docs", "/redoc", "/openapi.json"]
TELA = "tela de mentira"


@pytest.fixture
def com_build(tmp_path, monkeypatch):
    """Um build do React publicado, como no Docker.

    Sem ele o teste da documentação provaria o ambiente, e não o código: é só
    com o build no ar que o tratador de 404 das telas entra em cena, e era por
    ele que `/docs` respondia a tela em vez do 404 que o contrato promete.
    """
    (tmp_path / "index.html").write_text(f"<!doctype html><title>{TELA}</title>")
    monkeypatch.setenv("FRONTEND_BUILD", str(tmp_path))
    return tmp_path


class TestDocumentacao:
    """`/docs`, `/redoc` e `/openapi.json` publicam o desenho inteiro da API."""

    def test_o_build_esta_mesmo_no_ar(self, com_build, pedir):
        # A premissa dos dois testes abaixo: se o build não estivesse publicado,
        # o 404 deles passaria por falta de telas, não por causa do código.
        resposta = pedir(criar_app(PUBLICADO), "/painel")

        assert resposta.status_code == HTTPStatus.OK
        assert TELA in resposta.text

    @pytest.mark.parametrize("caminho", DOCUMENTACAO)
    def test_ligada_no_ambiente_local(self, com_build, pedir, caminho):
        resposta = pedir(criar_app(Configuracao()), caminho)

        assert resposta.status_code == HTTPStatus.OK
        # É a documentação de verdade, e não a tela do React.
        assert TELA not in resposta.text

    @pytest.mark.parametrize("caminho", DOCUMENTACAO)
    def test_desligada_quando_publicado(self, com_build, pedir, caminho):
        resposta = pedir(criar_app(PUBLICADO), caminho)

        # Uma rota que não existe não tem como ter falha de autorização — mas só
        # se ela de fato não existir: caindo na SPA, o 404 vira 200 com uma tela.
        assert resposta.status_code == HTTPStatus.NOT_FOUND
        assert TELA not in resposta.text

    def test_publicado_sem_origens_nao_sobe(self):
        # Um padrão permissivo que sobrevivesse à publicação seria pior que
        # nenhuma conferência, porque pareceria que há uma.
        with pytest.raises(RuntimeError, match="ORIGENS_PERMITIDAS"):
            criar_app(Configuracao(ambiente="publicado"))


class TestOCorpoDasTresRotas:
    """Campo a campo, como a T33 consumiu enquanto a rota não existia."""

    def test_o_login_devolve_so_quem_entrou(self, api, usuario, enviar):
        resposta = entrar(enviar, api)

        assert resposta.status_code == HTTPStatus.OK
        assert resposta.json() == {"usuario": NOME}

    def test_o_corpo_do_login_nunca_traz_o_token(self, api, usuario, enviar):
        resposta = entrar(enviar, api)

        # O token mora no cookie `HttpOnly`. No corpo ele seria legível por
        # JavaScript, que é exatamente o que o `HttpOnly` evita.
        assert resposta.cookies[NOME_DO_COOKIE] not in resposta.text
        assert resposta.json() == {"usuario": NOME}

    def test_a_consulta_devolve_o_mesmo_corpo(self, api, pedir, cookie):
        resposta = pedir(api, "/api/sessao", cookies=cookie)

        assert resposta.status_code == HTTPStatus.OK
        assert resposta.json() == {"usuario": NOME}

    def test_sair_responde_204_sem_corpo(self, api, requisitar, cookie):
        resposta = requisitar(api, "DELETE", "/api/sessao", cookies=cookie)

        assert resposta.status_code == HTTPStatus.NO_CONTENT
        assert resposta.content == b""

    def test_o_login_recusa_campo_que_nao_existe(self, api, usuario, enviar):
        resposta = enviar(
            api,
            "/api/sessao",
            json={"usuario": NOME, "senha": SENHA, "lembrar": True},
        )

        assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


class TestOCookie:
    """O cookie é cortesia ao navegador; quem decide a validade é a tabela."""

    def test_sai_httponly_samesite_lax_e_com_max_age_da_validade(
        self, montar_api_com, usuario, enviar
    ):
        api = montar_api_com(Configuracao(sessao_validade_horas=48))

        bruto = entrar(enviar, api).headers["set-cookie"].lower()

        assert "httponly" in bruto
        assert "samesite=lax" in bruto
        assert f"max-age={48 * 3600}" in bruto
        # Em `http://localhost` o navegador recusaria o cookie com `Secure`, e o
        # desenvolvimento pararia.
        assert "secure" not in bruto

    def test_secure_entra_quando_publicado(self, publicada, usuario, enviar):
        resposta = entrar(enviar, publicada, origem="https://encaminha.exemplo")

        assert "secure" in resposta.headers["set-cookie"].lower()

    def test_a_tabela_guarda_o_hash_e_nao_o_token(self, api, sessao, usuario, enviar):
        token = entrar(enviar, api).cookies[NOME_DO_COOKIE]

        guardada = sessao.scalar(select(Sessao))

        assert guardada is not None
        assert guardada.token_hash == hash_do_token(token)
        assert token not in guardada.token_hash

    def test_sessao_vencida_responde_401_mesmo_com_o_cookie(
        self, api, sessao, pedir, cookie
    ):
        # Quem decide é `expira_em`, não o `Max-Age` que o navegador recebeu:
        # cookie é dado do cliente, e dado do cliente não decide validade.
        sessao.execute(
            update(Sessao).values(expira_em=datetime.now(UTC) - timedelta(minutes=1))
        )
        sessao.flush()

        resposta = pedir(api, "/api/sessao", cookies=cookie)

        assert resposta.status_code == HTTPStatus.UNAUTHORIZED

    def test_sair_apaga_a_linha_e_o_cookie_para_de_funcionar(
        self, api, sessao, requisitar, pedir, cookie
    ):
        requisitar(api, "DELETE", "/api/sessao", cookies=cookie)

        assert sessao.scalar(select(Sessao)) is None
        assert (
            pedir(api, "/api/sessao", cookies=cookie).status_code
            == HTTPStatus.UNAUTHORIZED
        )

    def test_o_login_apaga_as_sessoes_vencidas_inclusive_de_outros(
        self, api, sessao, usuario, hash_da_senha, enviar
    ):
        outro = Usuario(nome=OUTRO_NOME, senha_hash=hash_da_senha)
        sessao.add(outro)
        sessao.flush()
        sessao.add(
            Sessao(
                usuario_id=outro.id,
                token_hash=hash_do_token("token-vencido"),
                expira_em=datetime.now(UTC) - timedelta(hours=1),
            )
        )
        sessao.flush()

        entrar(enviar, api)

        restantes = sessao.scalars(select(Sessao)).all()

        assert [linha.usuario_id for linha in restantes] == [usuario.id]


class TestCredenciais:
    """Usuário errado e senha errada respondem igual — e custam igual."""

    def test_senha_errada_e_usuario_inexistente_dao_a_mesma_resposta(
        self, api, usuario, enviar
    ):
        senha_errada = entrar(enviar, api, chave="outra-senha-fict")
        nome_inexistente = entrar(enviar, api, nome="ninguem")

        assert senha_errada.status_code == HTTPStatus.UNAUTHORIZED
        assert nome_inexistente.status_code == senha_errada.status_code
        assert nome_inexistente.json() == senha_errada.json()
        assert senha_errada.json() == {"detail": CREDENCIAL_RECUSADA}

    def test_o_usuario_inexistente_tambem_paga_uma_derivacao(
        self, api, contar_derivacoes, enviar
    ):
        # Sem isto, a diferença de tempo entre as duas respostas diria quais
        # nomes existem.
        entrar(enviar, api, nome="ninguem")

        assert contar_derivacoes() == 1

    @pytest.mark.parametrize(
        ("nome", "chave"),
        [
            ("n" * 61, SENHA),
            ("", SENHA),
            (NOME, "curta"),
            (NOME, "s" * 129),
        ],
        ids=["nome longo", "nome vazio", "senha curta", "senha longa"],
    )
    def test_tamanho_fora_do_limite_recusa_sem_derivar(
        self, api, usuario, contar_derivacoes, enviar, nome, chave
    ):
        # O `scrypt` deriva sobre a senha inteira: sem teto, daria para mandar
        # megabytes e cobrar o custo deles do servidor, por dentro do semáforo.
        resposta = entrar(enviar, api, nome=nome, chave=chave)

        assert resposta.status_code == HTTPStatus.UNAUTHORIZED
        assert resposta.json() == {"detail": CREDENCIAL_RECUSADA}
        assert contar_derivacoes() == 0

    def test_caractere_nulo_no_usuario_recusa_sem_tocar_no_banco(
        self, api, sessao, usuario, contar_derivacoes, enviar
    ):
        # O PostgreSQL recusa `\x00` em `text`, e o nome entra na tabela dos
        # contadores antes de qualquer outra coisa: sem esta conferência o
        # pedido morria com 500 no meio da consulta. E um 500 ali é uma resposta
        # **diferente** do 401 de todo mundo, então viraria um jeito de
        # distinguir o que o contrato quer indistinguível.
        resposta = entrar(enviar, api, nome=f"{NOME}\x00")

        assert resposta.status_code == HTTPStatus.UNAUTHORIZED
        assert resposta.json() == {"detail": CREDENCIAL_RECUSADA}
        assert contar_derivacoes() == 0
        # Nem o contador foi tocado: a recusa vem antes de qualquer consulta.
        assert sessao.scalars(select(LimiteDeAcesso)).all() == []

    def test_caractere_nulo_na_senha_e_so_senha_errada(self, api, usuario, enviar):
        # A senha não é gravada em lugar nenhum — é derivada e comparada —,
        # então não há consulta para derrubar. Ela segue o caminho de sempre e
        # recebe o 401 de sempre: recusá-la antes tiraria de alguém uma senha
        # que o servidor aceita.
        resposta = entrar(enviar, api, chave=f"senha-com\x00{SENHA}")

        assert resposta.status_code == HTTPStatus.UNAUTHORIZED
        assert resposta.json() == {"detail": CREDENCIAL_RECUSADA}

    @pytest.mark.parametrize("campo", sorted(TICKET))
    def test_caractere_nulo_no_formulario_publico_nao_derruba_a_rota(
        self, api, enviar, campo
    ):
        # O que vale para o usuário vale para os três campos do formulário: o
        # 422 aponta o campo, e o 500 não acontece.
        resposta = enviar(
            api, "/api/tickets", json={**TICKET, campo: f"{TICKET[campo]}\x00"}
        )

        assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert [erro["campo"] for erro in resposta.json()["erros"]] == [campo]

    def test_o_login_certo_nao_gasta_o_limite(self, api, sessao, usuario, enviar):
        entrar(enviar, api)

        # A tentativa é registrada antes do `scrypt` e descartada depois dele:
        # quem acerta não consome o orçamento de quem erra.
        assert sessao.scalars(select(LimiteDeAcesso)).all() == []


class TestLimiteDeTentativas:
    """Conferido **antes** do `scrypt`, senão o limite vira o próprio ataque."""

    def errar(self, enviar, api, vezes: int) -> None:
        for _ in range(vezes):
            entrar(enviar, api, chave="errada-mas-longa")

    def test_recusa_na_sexta_falha_com_retry_after(self, api, usuario, enviar):
        self.errar(enviar, api, 5)

        barrada = entrar(enviar, api, chave="errada-mas-longa")

        assert barrada.status_code == HTTPStatus.TOO_MANY_REQUESTS
        assert int(barrada.headers["retry-after"]) > 0

    def test_a_tentativa_barrada_nao_chega_a_verificar_senha(
        self, api, usuario, contar_derivacoes, enviar
    ):
        self.errar(enviar, api, 5)
        derivacoes = contar_derivacoes()

        barrada = entrar(enviar, api, chave="errada-mas-longa")

        assert barrada.status_code == HTTPStatus.TOO_MANY_REQUESTS
        # A tentativa barrada ainda pagaria os 32 MiB se o limite viesse depois.
        assert contar_derivacoes() == derivacoes == 5

    def test_a_senha_certa_tambem_espera_depois_do_limite(self, api, usuario, enviar):
        self.errar(enviar, api, 5)

        assert entrar(enviar, api).status_code == HTTPStatus.TOO_MANY_REQUESTS

    def test_volta_a_aceitar_depois_da_janela(self, api, sessao, usuario, enviar):
        self.errar(enviar, api, 5)
        assert entrar(enviar, api).status_code == HTTPStatus.TOO_MANY_REQUESTS

        # O relógio anda para trás nas linhas, em vez de o teste esperar quinze
        # minutos de verdade.
        sessao.execute(
            update(LimiteDeAcesso).values(
                criado_em=datetime.now(UTC) - timedelta(minutes=16)
            )
        )
        sessao.flush()

        assert entrar(enviar, api).status_code == HTTPStatus.OK

    def test_o_semaforo_cheio_responde_503_com_retry_after(
        self, api, usuario, semaforo_cheio, enviar
    ):
        resposta = entrar(enviar, api)

        # Espera por outro motivo que o 429: um é o limite de tentativas, o
        # outro é memória, e a tela diz coisas diferentes para cada um.
        assert resposta.status_code == HTTPStatus.SERVICE_UNAVAILABLE
        assert int(resposta.headers["retry-after"]) > 0

    def test_o_503_nao_gasta_a_tentativa(
        self, api, sessao, usuario, semaforo_cheio, enviar
    ):
        entrar(enviar, api)

        # A senha nem chegou a ser conferida: a fila do semáforo não pode gastar
        # o orçamento de quem não digitou nada errado.
        assert sessao.scalars(select(LimiteDeAcesso)).all() == []


class TestLimiteDoFormulario:
    """O canal é público, então o limite é por IP — e o IP vem do lugar certo."""

    def mandar(self, enviar, api, **kwargs):
        return enviar(api, "/api/tickets", json=TICKET, **kwargs)

    def test_recusa_depois_do_teto_com_retry_after(self, montar_api_com, enviar):
        api = montar_api_com(Configuracao(formulario_tickets_por_ip=2))

        aceitos = [self.mandar(enviar, api).status_code for _ in range(2)]
        barrado = self.mandar(enviar, api)

        assert aceitos == [HTTPStatus.CREATED, HTTPStatus.CREATED]
        assert barrado.status_code == HTTPStatus.TOO_MANY_REQUESTS
        assert int(barrado.headers["retry-after"]) > 0

    def test_o_ticket_aceito_continua_nascendo_pendente(self, montar_api_com, enviar):
        # A garantia da v1: o ticket é salvo antes de qualquer chamada à IA, e
        # nenhuma trava nova pode comê-la.
        api = montar_api_com(Configuracao(formulario_tickets_por_ip=2))

        criado = self.mandar(enviar, api)

        assert criado.status_code == HTTPStatus.CREATED
        assert criado.json()["status"] == "pendente"

    def test_sem_proxy_confiavel_o_cabecalho_e_ignorado(self, montar_api_com, enviar):
        api = montar_api_com(Configuracao(formulario_tickets_por_ip=1))

        self.mandar(enviar, api)
        # Qualquer um manda este cabeçalho. Aceitá-lo sempre daria a cada
        # requisição um balde novo, e o limite viraria enfeite.
        disfarcado = self.mandar(
            enviar, api, headers={"X-Forwarded-For": "198.51.100.7"}
        )

        assert disfarcado.status_code == HTTPStatus.TOO_MANY_REQUESTS

    def test_com_proxy_confiavel_vale_o_que_o_proxy_acrescentou(
        self, montar_api_com, enviar
    ):
        api = montar_api_com(
            Configuracao(formulario_tickets_por_ip=1, proxy_confiavel=True)
        )

        primeiro = self.mandar(enviar, api, headers=do_cliente())
        repetido = self.mandar(enviar, api, headers=do_cliente())
        outro_cliente = self.mandar(
            enviar, api, headers={"X-Forwarded-For": OUTRO_CLIENTE}
        )

        assert primeiro.status_code == HTTPStatus.CREATED
        assert repetido.status_code == HTTPStatus.TOO_MANY_REQUESTS
        # Outro endereço, outro balde: o limite é por cliente, não global.
        assert outro_cliente.status_code == HTTPStatus.CREATED


# O endereço que o proxy da frente acrescenta ao fim da lista: o cliente de
# verdade, visto por quem falou com ele.
CLIENTE_ATRAS_DO_PROXY = "198.51.100.7"
OUTRO_CLIENTE = "198.51.100.8"


def do_cliente(forjado: str = "") -> dict[str, str]:
    """O `X-Forwarded-For` como ele chega atrás de um proxy.

    O que o cliente escreve vem **antes**; o proxy acrescenta ao fim o endereço
    de quem falou com ele. `forjado` é a parte que o cliente inventou.
    """
    lista = f"{forjado}, {CLIENTE_ATRAS_DO_PROXY}" if forjado else CLIENTE_ATRAS_DO_PROXY
    return {"X-Forwarded-For": lista}


def em_dois_cabecalhos(forjado: str) -> list[tuple[str, str]]:
    """A mesma lista, partida em duas ocorrências do cabeçalho.

    É o jeito de escolher qual delas o servidor lê, se ele ler só uma.
    """
    return [
        ("X-Forwarded-For", forjado),
        ("X-Forwarded-For", CLIENTE_ATRAS_DO_PROXY),
    ]


class TestOEnderecoDoCliente:
    """Qual endereço entra no balde do limite, atrás de um proxy confiável.

    O defeito que estes testes guardam saiu de uma sondagem de verdade: doze
    logins errados, cada um com um `X-Forwarded-For` diferente, passaram sem
    nenhum 429 — a API lia o **primeiro** endereço da lista, que é escrito pelo
    cliente, e cada forja ganhava um balde novo. O limite virava enfeite.

    Os testes montam o cabeçalho **como ele chega atrás de um proxy**: a forja
    do cliente e, depois dela, o endereço que o proxy acrescentou. Bater direto
    na API com `PROXY_CONFIAVEL` ligado é outra coisa — ali não há proxy
    acrescentando nada, o único elemento é o forjado, e nenhuma regra de leitura
    de cabeçalho distingue isso. Aquele caso não se conserta no código, e um
    teste que esperasse 429 nele estaria pedindo uma regra errada: quem o fecha
    é a rede, deixando a API inalcançável por fora do proxy.
    """

    def test_doze_tentativas_com_ip_forjado_caem_no_mesmo_balde(
        self, montar_api_com, usuario, enviar
    ):
        api = montar_api_com(Configuracao(proxy_confiavel=True))

        codigos = [
            entrar(
                enviar,
                api,
                chave="errada-mas-longa",
                headers=do_cliente(f"203.0.113.{numero}"),
            ).status_code
            for numero in range(12)
        ]

        # O endereço real é o mesmo nas doze, então o balde é um só: cinco
        # falhas e o limite fecha. Antes da correção, passavam as doze.
        assert codigos[:5] == [HTTPStatus.UNAUTHORIZED] * 5
        assert codigos[5:] == [HTTPStatus.TOO_MANY_REQUESTS] * 7

    def test_o_cabecalho_repetido_tambem_cai_no_mesmo_balde(
        self, montar_api_com, usuario, enviar
    ):
        # `headers.get` devolveria só a primeira ocorrência, e quem mandasse
        # duas escolheria qual seria lida. As duas são uma lista só, na ordem em
        # que chegaram.
        api = montar_api_com(Configuracao(proxy_confiavel=True))

        codigos = [
            entrar(
                enviar,
                api,
                chave="errada-mas-longa",
                headers=em_dois_cabecalhos(f"203.0.113.{numero}"),
            ).status_code
            for numero in range(12)
        ]

        assert codigos[:5] == [HTTPStatus.UNAUTHORIZED] * 5
        assert codigos[5:] == [HTTPStatus.TOO_MANY_REQUESTS] * 7

    def test_a_lista_forjada_antes_do_proxy_nao_muda_o_balde(
        self, montar_api_com, enviar
    ):
        api = montar_api_com(
            Configuracao(formulario_tickets_por_ip=1, proxy_confiavel=True)
        )

        primeiro = enviar(api, "/api/tickets", json=TICKET, headers=do_cliente())
        com_lista_inteira = enviar(
            api,
            "/api/tickets",
            json=TICKET,
            headers=do_cliente("203.0.113.1, 203.0.113.2, 203.0.113.3"),
        )

        assert primeiro.status_code == HTTPStatus.CREATED
        assert com_lista_inteira.status_code == HTTPStatus.TOO_MANY_REQUESTS

    def test_sem_proxy_confiavel_o_cabecalho_continua_ignorado(
        self, montar_api_com, usuario, enviar
    ):
        api = montar_api_com(Configuracao())

        codigos = [
            entrar(
                enviar,
                api,
                chave="errada-mas-longa",
                headers=do_cliente(f"203.0.113.{numero}"),
            ).status_code
            for numero in range(6)
        ]

        # O endereço sai da conexão, e o cabeçalho não existe para a API.
        assert codigos[5] == HTTPStatus.TOO_MANY_REQUESTS


@pytest.fixture
def api_com_banco(banco_teste, hash_da_senha):
    """A API com uma sessão de banco **por requisição**, e um usuário gravado.

    É a única fixture daqui que escreve de verdade no banco de teste: doze
    requisições simultâneas precisam de doze sessões, e a sessão única das
    outras fixtures não seria concorrência nenhuma. O que foi gravado sai no
    fim, para o teste seguinte encontrar o banco como encontrou este.
    """
    api = FastAPI()
    api.state.configuracao = Configuracao()
    registrar_erros_de_validacao(api)
    registrar_cache_do_painel(api)
    api.include_router(roteador)
    api.state.sessoes = criar_fabrica_de_sessoes(banco_teste)

    with Session(banco_teste) as sessao:
        sessao.add(Usuario(nome=NOME, senha_hash=hash_da_senha))
        sessao.commit()
    try:
        yield api
    finally:
        with Session(banco_teste) as sessao:
            sessao.execute(delete(Sessao))
            sessao.execute(delete(LimiteDeAcesso))
            sessao.execute(delete(Usuario))
            sessao.commit()


def _doze_logins_simultaneos(api: FastAPI) -> list[Response]:
    """Doze tentativas erradas ao mesmo tempo, pela rota, no mesmo endereço."""

    async def tentar_todos() -> list[Response]:
        async with AsyncClient(
            transport=ASGITransport(app=api), base_url="http://teste"
        ) as cliente:
            return await gather(
                *(
                    cliente.post(
                        "/api/sessao",
                        json={"usuario": NOME, "senha": "errada-mas-longa"},
                        headers={"Origin": "http://localhost:5173"},
                    )
                    for _ in range(12)
                )
            )

    return run(tentar_todos())


class TestDozeAoMesmoTempo:
    """O limite vale mesmo com os pedidos chegando juntos.

    O defeito que este teste guarda já aconteceu: conferir o contador, derivar a
    senha e só então registrar a falha deixava as doze lerem o mesmo contador
    antes de a primeira escrever, e as doze passavam por um limite de cinco. A
    correção foi fazer da conferência e do registro uma operação só, com trava
    por endereço — e é pela ponta da API que ela é conferida aqui.
    """

    def test_so_cinco_chegam_ao_scrypt(self, api_com_banco, contar_derivacoes):
        respostas = _doze_logins_simultaneos(api_com_banco)

        codigos = [resposta.status_code for resposta in respostas]

        assert codigos.count(HTTPStatus.UNAUTHORIZED) == 5
        assert codigos.count(HTTPStatus.TOO_MANY_REQUESTS) == 7
        # A conta que importa: as outras sete não pagaram os 32 MiB de uma
        # derivação cada.
        assert contar_derivacoes() == 5
