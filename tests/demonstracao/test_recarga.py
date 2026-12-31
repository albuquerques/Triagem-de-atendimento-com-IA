from datetime import UTC, datetime, timedelta
from os import getenv
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, make_url, select, text

from app.db.conexao import criar_engine
from app.db.modelos import Artigo, Classificacao, Ticket
from app.demonstracao import banco
from app.demonstracao.dados import CONVERSAS, EXEMPLOS, VERSAO_DO_PROMPT
from app.demonstracao.recarga import recarregar
from app.formatos import CanalTicket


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


def _marcar(url):
    engine = criar_engine(url)
    with engine.begin() as conexao:
        marcador = conexao.scalar(
            text(
                "INSERT INTO tickets (nome, email, mensagem) "
                "VALUES ('Marcador de teste', 'marcador@exemplo.com', "
                "'Este dado deve sobreviver à recarga recusada') RETURNING id"
            )
        )
        antes = conexao.scalar(select(func.count(Ticket.id)))
    return engine, marcador, antes


def _afirmar_preservado(engine, marcador, antes):
    with engine.connect() as conexao:
        assert conexao.scalar(select(func.count(Ticket.id))) == antes
        assert conexao.scalar(select(Ticket.id).where(Ticket.id == marcador)) == marcador


def _retirar_marcador(engine, marcador):
    with engine.begin() as conexao:
        conexao.execute(text("DELETE FROM tickets WHERE id = :id"), {"id": marcador})
    engine.dispose()


def _url_com_host(url, host):
    return make_url(url).set(host=host).render_as_string(hide_password=False)


@pytest.mark.parametrize("url", [None, ""])
def test_sem_url_nao_abre_conexao(monkeypatch, url):
    monkeypatch.delenv("DEMONSTRACAO_DATABASE_URL", raising=False)
    if url is not None:
        monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", url)
    monkeypatch.setattr(banco, "criar_engine", lambda *_: pytest.fail("abriu o banco"))
    with pytest.raises(ValueError, match="DEMONSTRACAO_DATABASE_URL é obrigatória"):
        recarregar()


@pytest.mark.parametrize(
    ("host_principal", "host_demo"),
    [("127.0.0.1", "localhost"), ("localhost", "127.0.0.1")],
)
def test_aliases_do_mesmo_banco_real_recusam_sem_apagar(
    bancos_de_teste, monkeypatch, host_principal, host_demo
):
    real, _ = bancos_de_teste
    engine, marcador, antes = _marcar(real)
    try:
        monkeypatch.setenv("DATABASE_URL", _url_com_host(real, host_principal))
        monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", _url_com_host(real, host_demo))
        with pytest.raises(ValueError, match="deve terminar em _demonstracao"):
            recarregar()
        _afirmar_preservado(engine, marcador, antes)
    finally:
        _retirar_marcador(engine, marcador)


@pytest.mark.parametrize(
    ("host_principal", "host_demo", "query"),
    [
        ("127.0.0.1", "localhost", {}),
        ("localhost", "127.0.0.1", {}),
        ("127.0.0.1", "localhost", {"sslmode": "disable"}),
        ("localhost", "127.0.0.1", {"application_name": "x"}),
    ],
)
def test_identidade_recusa_mesmo_banco_sufixado_com_urls_diferentes(
    bancos_de_teste, monkeypatch, host_principal, host_demo, query
):
    real, demo = bancos_de_teste
    engine_real, marcador_real, antes_real = _marcar(real)
    engine_demo, marcador_demo, antes_demo = _marcar(demo)
    try:
        principal = make_url(demo).set(host=host_principal)
        demonstracao = make_url(demo).set(host=host_demo, query=query)
        monkeypatch.setenv("DATABASE_URL", principal.render_as_string(hide_password=False))
        monkeypatch.setenv(
            "DEMONSTRACAO_DATABASE_URL",
            demonstracao.render_as_string(hide_password=False),
        )
        with pytest.raises(ValueError, match="mesmo banco de DATABASE_URL"):
            recarregar()
        _afirmar_preservado(engine_real, marcador_real, antes_real)
        _afirmar_preservado(engine_demo, marcador_demo, antes_demo)
    finally:
        _retirar_marcador(engine_demo, marcador_demo)
        _retirar_marcador(engine_real, marcador_real)


def test_nome_sem_sufixo_recusa_sem_database_url_e_preserva_dados(
    bancos_de_teste, monkeypatch
):
    real, _ = bancos_de_teste
    engine, marcador, antes = _marcar(real)
    try:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", real)
        with pytest.raises(ValueError, match="deve terminar em _demonstracao"):
            recarregar()
        _afirmar_preservado(engine, marcador, antes)
    finally:
        _retirar_marcador(engine, marcador)


def test_identidade_indisponivel_recusa_sem_escrever(bancos_de_teste, monkeypatch):
    real, demo = bancos_de_teste
    engine_real, marcador_real, antes_real = _marcar(real)
    engine_demo, marcador_demo, antes_demo = _marcar(demo)
    try:
        monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://falso@localhost:1/fora")
        monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", demo)
        with pytest.raises(ValueError, match="Não foi possível identificar DATABASE_URL"):
            recarregar()
        _afirmar_preservado(engine_real, marcador_real, antes_real)
        _afirmar_preservado(engine_demo, marcador_demo, antes_demo)
    finally:
        _retirar_marcador(engine_demo, marcador_demo)
        _retirar_marcador(engine_real, marcador_real)


def test_recarga_distinta_substitui_tudo_e_preserva_o_principal(
    bancos_de_teste, monkeypatch
):
    real, demo = bancos_de_teste
    engine_real, marcador_real, antes_real = _marcar(real)
    engine_demo, _, _ = _marcar(demo)
    primeiro = datetime(2026, 1, 2, 12, tzinfo=UTC)
    segundo = primeiro + timedelta(days=1)
    try:
        monkeypatch.setenv("DATABASE_URL", real)
        monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", demo)
        assert recarregar(agora=primeiro) == len(EXEMPLOS) + len(CONVERSAS)
        _afirmar_preservado(engine_real, marcador_real, antes_real)
        assert recarregar(agora=segundo) == len(EXEMPLOS) + len(CONVERSAS)
        _afirmar_preservado(engine_real, marcador_real, antes_real)
        with engine_demo.connect() as conexao:
            assert conexao.scalar(select(func.count(Ticket.id))) == len(EXEMPLOS) + len(
                CONVERSAS
            )
            assert conexao.scalar(select(func.count(Artigo.id))) > 0
            chegada = conexao.scalar(
                select(Ticket.criado_em).where(Ticket.nome == EXEMPLOS[0].nome)
            )
            assert chegada == segundo - timedelta(hours=EXEMPLOS[0].horas_atras)
            classificacao = conexao.scalar(
                select(Classificacao.criado_em)
                .join(Ticket, Classificacao.ticket_id == Ticket.id)
                .where(Ticket.nome == EXEMPLOS[0].nome)
            )
            assert classificacao == chegada + timedelta(minutes=1)
            assert conexao.scalar(
                select(func.count(Ticket.id)).where(Ticket.canal == CanalTicket.FORMULARIO)
            ) == len(EXEMPLOS)
    finally:
        _retirar_marcador(engine_real, marcador_real)
        engine_demo.dispose()


def test_script_e_uma_casca_sem_copia_dos_exemplos():
    script = Path(__file__).resolve().parents[2] / "docs/demo/dados_de_exemplo.py"
    texto = script.read_text()
    assert "from app.demonstracao.recarga import principal" in texto
    assert "EXEMPLOS =" not in texto
    assert VERSAO_DO_PROMPT == "4"
