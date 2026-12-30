"""Apoio dos testes de ponta a ponta: a API e os workers como processos de verdade.

A API sobe em um processo próprio com Uvicorn e os testes falam com ela por HTTP,
como a tela faz. Cada worker é outro processo, iniciado pelo ponto de entrada de
`worker_de_teste.py`. Os dois lados compartilham o mesmo PostgreSQL de teste das
outras suítes, em um esquema só desta sessão do Pytest, que some no fim.

As esperas são sempre por condição e com prazo, nunca por pausa fixa: os testes
não sabem quando o worker vai acordar, e um prazo frouxo é mais rápido na média
do que uma pausa curta que às vezes não basta.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from os import environ, getenv, pathsep
from pathlib import Path
from subprocess import Popen, TimeoutExpired
from sys import executable
from time import monotonic, sleep
from typing import Any
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from httpx2 import Client, HTTPError
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.autenticacao.senha import gerar_hash
from app.conhecimento.regras import carregar_regras, ler_regras
from app.db.conexao import criar_engine
from app.db.modelos import (
    Artigo,
    Classificacao,
    Mensagem,
    TentativaIA,
    Ticket,
    Usuario,
)
from app.formatos import AutorMensagem, OrigemClassificacao, StatusTicket
from tests.integracao.telegram_falso import TelegramFalso

RAIZ = Path(__file__).resolve().parents[2]
WORKER_DE_TESTE = Path(__file__).resolve().parent / "worker_de_teste.py"
TELEGRAM_DE_TESTE = Path(__file__).resolve().parent / "telegram_de_teste.py"
# A mesma chave de app/iniciar_telegram.py: só um processo do Telegram por banco.
TRAVA_DO_TELEGRAM = 81721317

# Prazo de uma condição que depende só dos dois processos já no ar.
PRAZO_PADRAO_SEGUNDOS = 15.0
# Prazo da subida da API, que ainda inclui o início do interpretador.
PRAZO_DA_API_SEGUNDOS = 30.0
INTERVALO_DE_CONSULTA_SEGUNDOS = 0.02
ENCERRAMENTO_SEGUNDOS = 10.0

MENSAGEM_PADRAO = "Minha assinatura foi cobrada duas vezes neste mês."

# O usuário do painel, criado uma vez por sessão de teste. A senha é fictícia e
# o hash dela custa uma derivação só, que é o preço de usar o login de verdade
# em vez de um atalho.
USUARIO_DO_PAINEL = "atendente"
SENHA_DO_PAINEL = "senha-ficticia-123"
# A limpeza entre os testes. `classificacao_artigos` aponta para
# `classificacoes` e para `artigos`, então as três entram juntas: o PostgreSQL
# recusa truncar uma tabela referenciada sem a que a referencia.
#
# `artigos` entra na limpeza para cada teste declarar as regras com que conta.
# A base carregada uma vez por sessão seria mais barata, mas os testes da v1.2
# desativam e editam regras, e uma regra desativada por um teste mudaria o que a
# busca oferece ao teste seguinte. Recarregar as treze regras custa um punhado
# de inserções, bem menos do que subir os processos.
TABELAS = (
    # `limites_de_acesso` é contador, não dado: um teste que herdasse o contador
    # do anterior ficaria intermitente, e o teto por IP do formulário bateria no
    # teste seguinte por causa dos tickets deste.
    "limites_de_acesso",
    "tickets",
    "classificacoes",
    "classificacao_artigos",
    "artigos",
    "tentativas_ia",
    "mensagens",
)


def _esperar(condicao: Callable[[], Any], *, mensagem: str, prazo: float) -> Any:
    """Devolve o primeiro resultado verdadeiro da condição dentro do prazo."""
    limite = monotonic() + prazo
    while True:
        resultado = condicao()
        if resultado:
            return resultado
        if monotonic() >= limite:
            raise AssertionError(f"{mensagem} em até {prazo:.0f} s.")
        sleep(INTERVALO_DE_CONSULTA_SEGUNDOS)


def _encerrar(processo: Popen) -> int:
    """Encerra o processo com SIGTERM e só recorre ao SIGKILL se ele insistir."""
    if processo.poll() is None:
        processo.terminate()
        try:
            processo.wait(timeout=ENCERRAMENTO_SEGUNDOS)
        except TimeoutExpired:
            processo.kill()
            processo.wait(timeout=ENCERRAMENTO_SEGUNDOS)
    return processo.returncode


@pytest.fixture(scope="session")
def url_do_esquema():
    """Esquema próprio no banco de teste, com as migrações aplicadas."""
    url = getenv("DATABASE_TEST_URL")
    if not url:
        pytest.skip("Defina DATABASE_TEST_URL para rodar os testes PostgreSQL.")

    esquema = f"teste_integracao_{uuid4().hex}"
    url_base = make_url(url)
    opcoes = (
        *url_base.normalized_query.get("options", ()),
        f"-c search_path={esquema} -c lock_timeout=5000",
    )
    url_esquema = url_base.update_query_dict({"options": " ".join(opcoes)})
    banco_base = criar_engine(url)
    try:
        with banco_base.begin() as conexao:
            conexao.execute(CreateSchema(esquema))
        try:
            config = Config(str(RAIZ / "alembic.ini"))
            config.attributes["database_url"] = url_esquema
            command.upgrade(config, "head")
            yield url_esquema
        finally:
            with banco_base.begin() as conexao:
                conexao.execute(DropSchema(esquema, cascade=True))
    finally:
        banco_base.dispose()


@pytest.fixture(scope="session")
def banco(url_do_esquema):
    engine = criar_engine(url_do_esquema)
    try:
        yield engine
    finally:
        engine.dispose()


def _com_a_raiz(atual: str | None) -> str:
    """Põe a raiz do projeto na frente do `PYTHONPATH` que já existir."""
    if not atual:
        return str(RAIZ)
    return pathsep.join([str(RAIZ), atual])


@pytest.fixture(scope="session")
def ambiente(url_do_esquema) -> dict[str, str]:
    """Ambiente dos dois processos: o esquema do teste e sempre o cliente falso.

    A chave do Gemini sai do ambiente para não chegar a nenhum dos processos,
    mesmo quando ela está definida no terminal de quem roda os testes.
    """
    variaveis = {
        **environ,
        "DATABASE_URL": url_do_esquema.render_as_string(hide_password=False),
        # Os três processos são scripts chamados por caminho, então o Python
        # coloca a pasta do script em `sys.path`, não a raiz do projeto: sem
        # isto, eles importariam o `app` instalado no ambiente em vez do desta
        # pasta, e uma instalação antiga passaria a ser o que a suíte testa.
        "PYTHONPATH": _com_a_raiz(environ.get("PYTHONPATH")),
        "IA_CLIENTE": "falso",
        # Mínimo aceito pela configuração: o worker reconsulta a fila a cada
        # segundo, então um ticket criado com ele no ar entra logo em seguida.
        "WORKER_INTERVALO_CONSULTA_SEGUNDOS": "1",
        # Uma falha recuperável reagenda o ticket para muito depois do teste,
        # para a contagem de tentativas não depender do relógio.
        "WORKER_REAGENDAMENTO_SEGUNDOS": "300",
        "IA_TIMEOUT_TOTAL_SEGUNDOS": "20",
        "PYTHONUNBUFFERED": "1",
    }
    variaveis.pop("GEMINI_API_KEY", None)
    return variaveis


@pytest.fixture(scope="session")
def endereco_da_api(ambiente) -> str:
    """Sobe a API com Uvicorn e devolve o endereço em que ela atende."""
    porta = getenv("API_PORT", "8004")
    endereco = f"http://127.0.0.1:{porta}"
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
        env=ambiente,
    )
    try:
        with Client(base_url=endereco, timeout=5) as cliente:
            _esperar(
                lambda: _api_no_ar(cliente, processo, porta),
                mensagem="A API não respondeu em /api/saude",
                prazo=PRAZO_DA_API_SEGUNDOS,
            )
        yield endereco
    finally:
        _encerrar(processo)


def _api_no_ar(cliente: Client, processo: Popen, porta: str) -> bool:
    if processo.poll() is not None:
        raise AssertionError(
            f"O processo da API terminou com código {processo.returncode}. "
            f"Confira se a porta {porta} está livre ou use API_PORT."
        )
    try:
        return cliente.get("/api/saude").status_code == HTTPStatus.OK
    except HTTPError:
        return False


@pytest.fixture(scope="session")
def cliente_publico(endereco_da_api):
    """Cliente **sem sessão**, no lugar de quem só abre o formulário público.

    Ele existe separado de propósito: o formulário é a única porta que não pede
    login, e um cliente único que fizesse login apagaria a diferença. Se um dia
    `POST /api/tickets` passar a exigir sessão, é por este fixture que o teste
    grita.

    O `Origin` vai junto, e não é login: toda escrita da API o exige, e o
    navegador o manda em todo `POST`, inclusive o da própria página. Este é o
    caso de todo dia do formulário.
    """
    with Client(
        base_url=endereco_da_api, timeout=10, headers={"Origin": endereco_da_api}
    ) as cliente_http:
        yield cliente_http


@pytest.fixture(scope="session")
def usuario_do_painel(banco):
    """Grava o usuário que o painel usa, como o comando do servidor faria."""
    with Session(banco) as sessao:
        sessao.add(
            Usuario(nome=USUARIO_DO_PAINEL, senha_hash=gerar_hash(SENHA_DO_PAINEL))
        )
        sessao.commit()
    return USUARIO_DO_PAINEL


@pytest.fixture(scope="session")
def cliente_do_painel(endereco_da_api, usuario_do_painel):
    """Cliente **com sessão**, no lugar da tela do painel depois do login.

    A sessão é aberta pela rota de verdade, e o cookie fica no cliente, como
    ficaria no navegador. O `Origin` acompanha toda requisição porque as rotas
    que escrevem o exigem — é a segunda tranca do contrato, e sem ele a escrita
    responderia 403 mesmo com a sessão válida.
    """
    with Client(
        base_url=endereco_da_api, timeout=10, headers={"Origin": endereco_da_api}
    ) as cliente_http:
        entrada = cliente_http.post(
            "/api/sessao",
            json={"usuario": usuario_do_painel, "senha": SENHA_DO_PAINEL},
        )
        assert entrada.status_code == HTTPStatus.OK, entrada.text
        yield cliente_http


@pytest.fixture(autouse=True)
def banco_limpo(banco):
    """Cada teste começa sem tickets, porque os processos são compartilhados."""
    with banco.begin() as conexao:
        conexao.execute(text(f"TRUNCATE {', '.join(TABELAS)} RESTART IDENTITY"))


@pytest.fixture
def esperar():
    """Espera por uma condição, com prazo, no lugar de uma pausa fixa."""

    def aguardar(
        condicao: Callable[[], Any],
        *,
        mensagem: str,
        prazo: float = PRAZO_PADRAO_SEGUNDOS,
    ) -> Any:
        return _esperar(condicao, mensagem=mensagem, prazo=prazo)

    return aguardar


@pytest.fixture
def criar_ticket(cliente_publico):
    """Envia o formulário público e devolve a resposta da API, **sem sessão**.

    É de propósito que este fixture não faça login: o formulário é a porta que
    o contrato mantém aberta, e trocar a falta de sessão por um login aqui
    esconderia o dia em que ela fechasse por engano.
    """

    def enviar(mensagem: str = MENSAGEM_PADRAO):
        return cliente_publico.post(
            "/api/tickets",
            json={
                "nome": "Cliente fictício",
                "email": "cliente@exemplo.com",
                "mensagem": mensagem,
            },
        )

    return enviar


@pytest.fixture
def ticket_pendente(criar_ticket) -> int:
    """Um ticket recém-enviado, ainda sem classificação."""
    resposta = criar_ticket()
    assert resposta.status_code == HTTPStatus.CREATED
    return resposta.json()["id"]


@pytest.fixture
def esperar_status(cliente_do_painel, esperar):
    """Acompanha o ticket pelo detalhe da API até ele chegar ao status esperado."""

    def aguardar(ticket_id: int, status: StatusTicket, **extras) -> dict:
        def conferir() -> dict | None:
            detalhe = cliente_do_painel.get(f"/api/tickets/{ticket_id}").json()
            return detalhe if detalhe["status"] == status else None

        return esperar(
            conferir,
            mensagem=f"O ticket {ticket_id} não chegou a '{status}'",
            **extras,
        )

    return aguardar


@dataclass(frozen=True)
class Registros:
    """Leitura e preparo direto do banco, para conferir o que os processos gravaram."""

    sessoes: sessionmaker[Session]

    def status(self, ticket_id: int) -> StatusTicket:
        with self.sessoes() as sessao:
            return sessao.get(Ticket, ticket_id).status

    def tentativas(self, ticket_id: int) -> int:
        with self.sessoes() as sessao:
            return sessao.get(Ticket, ticket_id).tentativas

    def resultados(self, ticket_id: int) -> list[str]:
        """Resultado de cada chamada à IA, na ordem em que o worker as gravou."""
        with self.sessoes() as sessao:
            return list(
                sessao.scalars(
                    select(TentativaIA.resultado)
                    .where(TentativaIA.ticket_id == ticket_id)
                    .order_by(TentativaIA.id)
                )
            )

    def classificacoes(self, ticket_id: int) -> list[OrigemClassificacao]:
        with self.sessoes() as sessao:
            return list(
                sessao.scalars(
                    select(Classificacao.origem)
                    .where(Classificacao.ticket_id == ticket_id)
                    .order_by(Classificacao.id)
                )
            )

    def vencer_reserva(self, ticket_id: int, *, tentativas: int | None = None) -> None:
        """Adianta o relógio da fila: a reserva de cinco minutos passa a estar vencida.

        É o que os testes usam no lugar de esperar o prazo real da reserva. Com
        `tentativas`, também escolhe qual será o número da próxima reserva.
        """
        with self.sessoes.begin() as sessao:
            ticket = sessao.get(Ticket, ticket_id, with_for_update=True)
            if tentativas is not None:
                ticket.tentativas = tentativas
            ticket.proxima_tentativa_em = sessao.scalar(
                text("SELECT clock_timestamp() - interval '1 second'")
            )


@pytest.fixture
def registros(banco) -> Registros:
    return Registros(sessionmaker(banco))


@dataclass
class WorkerDeTeste:
    """Um worker em processo separado, com o roteiro de respostas do teste."""

    processo: Popen
    chamadas: Path
    liberacao: Path
    artigos: Path

    def regras_entregues(self) -> list[list[str]]:
        """Os títulos das regras que cada chamada à IA levou, na ordem das chamadas.

        É o que o worker **entregou**, lido do processo dele, e não o que a API
        mostra depois: só assim o teste separa a regra que chegou ao prompt da
        regra que ficou gravada na classificação.
        """
        if not self.artigos.exists():
            return []
        return [
            [artigo["titulo"] for artigo in json.loads(linha)["artigos"]]
            for linha in self.artigos.read_text(encoding="utf-8").splitlines()
        ]

    def chamadas_iniciadas(self) -> int:
        """Quantas chamadas à IA já começaram, inclusive a que está em pausa."""
        if not self.chamadas.exists():
            return 0
        return len(self.chamadas.read_text(encoding="utf-8").splitlines())

    def liberar(self) -> None:
        """Deixa a chamada em pausa terminar com sucesso."""
        self.liberacao.touch()

    def esta_ativo(self) -> bool:
        return self.processo.poll() is None

    def matar(self) -> None:
        """Derruba o processo sem encerramento limpo, como uma queda."""
        self.processo.kill()
        self.processo.wait(timeout=ENCERRAMENTO_SEGUNDOS)

    def encerrar(self) -> int:
        """Pede o encerramento limpo e espera a saída, que só vem após o ticket."""
        return _encerrar(self.processo)


@pytest.fixture
def worker(ambiente, tmp_path):
    """Inicia workers com roteiro e garante o encerramento de todos no fim do teste."""
    iniciados: list[WorkerDeTeste] = []

    def iniciar(*roteiro: str) -> WorkerDeTeste:
        pasta = tmp_path / f"worker-{len(iniciados)}"
        pasta.mkdir()
        chamadas = pasta / "chamadas.txt"
        liberacao = pasta / "liberar"
        artigos = pasta / "artigos.jsonl"
        processo = Popen(
            [executable, str(WORKER_DE_TESTE)],
            cwd=RAIZ,
            env={
                **ambiente,
                "T13_ROTEIRO": ",".join(roteiro),
                "T13_CHAMADAS": str(chamadas),
                "T13_LIBERAR": str(liberacao),
                "T23_ARTIGOS": str(artigos),
            },
        )
        worker_iniciado = WorkerDeTeste(processo, chamadas, liberacao, artigos)
        iniciados.append(worker_iniciado)
        return worker_iniciado

    try:
        yield iniciar
    finally:
        for worker_iniciado in iniciados:
            worker_iniciado.encerrar()


@pytest.fixture
def telegram_falso():
    """O servidor local que imita a API do bot, um por teste."""
    falso = TelegramFalso()
    try:
        yield falso
    finally:
        falso.encerrar()


def _trava_do_telegram_livre(banco) -> bool:
    """O advisory lock é do banco inteiro, não do esquema do teste.

    Depois de uma queda, o PostgreSQL só solta a trava quando percebe que o
    cliente sumiu. Tomar e devolver a trava aqui é a forma de esperar por isso
    sem pausa fixa, antes de subir o processo seguinte.
    """
    with banco.connect() as conexao:
        tomada = conexao.scalar(
            text("SELECT pg_try_advisory_lock(:chave)"), {"chave": TRAVA_DO_TELEGRAM}
        )
        if tomada:
            conexao.execute(
                text("SELECT pg_advisory_unlock(:chave)"), {"chave": TRAVA_DO_TELEGRAM}
            )
        return bool(tomada)


@dataclass
class TelegramDeTeste:
    """O processo do Telegram, em processo separado, como no Compose."""

    processo: Popen

    def esta_ativo(self) -> bool:
        return self.processo.poll() is None

    def matar(self) -> None:
        """Derruba sem encerramento limpo, como uma queda."""
        self.processo.kill()
        self.processo.wait(timeout=ENCERRAMENTO_SEGUNDOS)

    def encerrar(self) -> int:
        return _encerrar(self.processo)


@pytest.fixture
def telegram(ambiente, banco, telegram_falso, esperar):
    """Sobe o processo do Telegram apontado para o servidor falso."""
    iniciados: list[TelegramDeTeste] = []

    def iniciar() -> TelegramDeTeste:
        esperar(
            lambda: _trava_do_telegram_livre(banco),
            mensagem="A trava do processo do Telegram não foi liberada",
        )
        processo = Popen(
            [executable, str(TELEGRAM_DE_TESTE)],
            cwd=RAIZ,
            env={**ambiente, "T19_TELEGRAM_URL": telegram_falso.endereco},
        )
        iniciado = TelegramDeTeste(processo)
        iniciados.append(iniciado)
        return iniciado

    try:
        yield iniciar
    finally:
        for iniciado in iniciados:
            iniciado.encerrar()


@pytest.fixture
def conversa(cliente_do_painel, esperar):
    """Lê a conversa de um ticket pela API, como a tela faz."""

    def ler(ticket_id: int) -> list[dict]:
        return cliente_do_painel.get(f"/api/tickets/{ticket_id}").json()["conversa"]

    return ler


@pytest.fixture
def esperar_ticket_do_chat(banco, esperar):
    """Espera o processo do Telegram gravar o ticket aberto daquele chat."""

    sessoes = sessionmaker(banco)

    def aguardar(chat: int, **extras) -> int:
        def procurar() -> int | None:
            with sessoes() as sessao:
                return sessao.scalar(
                    select(Ticket.id).where(
                        Ticket.telegram_chat_id == chat,
                        Ticket.resolvido_em.is_(None),
                    )
                )

        return esperar(
            procurar, mensagem=f"Nenhum ticket aberto para o chat {chat}", **extras
        )

    return aguardar


@pytest.fixture
def falas_do_cliente(banco):
    """Os textos que o cliente mandou, na ordem, lidos direto do banco."""

    sessoes = sessionmaker(banco)

    def ler(ticket_id: int) -> list[str]:
        with sessoes() as sessao:
            return list(
                sessao.scalars(
                    select(Mensagem.texto)
                    .where(
                        Mensagem.ticket_id == ticket_id,
                        Mensagem.autor == AutorMensagem.CLIENTE,
                    )
                    .order_by(Mensagem.id)
                )
            )

    return ler


@dataclass(frozen=True)
class BaseDeConhecimento:
    """As regras iniciais já no banco, pelo mesmo caminho de uma instalação.

    A carga é a de `python -m app.carregar_regras`, com o arquivo versionado de
    verdade: as regras com que a suíte conta são as que o projeto entrega, não um
    texto escrito para o teste passar.
    """

    sessoes: sessionmaker[Session]
    id_por_chave: dict[str, int]

    def id(self, chave: str) -> int:
        return self.id_por_chave[chave]

    def texto(self, chave: str) -> tuple[str, str]:
        """O título e o conteúdo que a regra tem agora no banco."""
        with self.sessoes() as sessao:
            artigo = sessao.get(Artigo, self.id(chave))
            return artigo.titulo, artigo.conteudo


@pytest.fixture
def base_de_conhecimento(banco) -> BaseDeConhecimento:
    """Carrega as regras iniciais no banco já limpo deste teste."""
    sessoes = sessionmaker(banco)
    with sessoes.begin() as sessao:
        carregar_regras(sessao, ler_regras())
    with sessoes() as sessao:
        id_por_chave = {
            chave: id_
            for id_, chave in sessao.execute(select(Artigo.id, Artigo.chave)).all()
        }
    return BaseDeConhecimento(sessoes, id_por_chave)


@pytest.fixture
def regras_do_detalhe(cliente_do_painel):
    """As regras que a classificação vigente do ticket usou, lidas pela API."""

    def ler(ticket_id: int) -> list[dict]:
        detalhe = cliente_do_painel.get(f"/api/tickets/{ticket_id}").json()
        return detalhe["classificacao"]["regras"]

    return ler
