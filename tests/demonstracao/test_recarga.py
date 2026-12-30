from datetime import UTC, datetime, timedelta
from os import getenv
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, inspect, select, text

from app.db.conexao import criar_engine
from app.db.modelos import Artigo, Classificacao, Ticket
from app.demonstracao import banco
from app.demonstracao.dados import CONVERSAS, EXEMPLOS
from app.demonstracao.recarga import recarregar
from app.formatos import CanalTicket


@pytest.mark.parametrize("url", [None, ""])
def test_sem_url_nao_abre_conexao(monkeypatch, url):
    monkeypatch.delenv("DEMONSTRACAO_DATABASE_URL", raising=False)
    if url is not None:
        monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", url)
    monkeypatch.setattr(banco, "criar_engine", lambda *_: pytest.fail("abriu o banco"))
    with pytest.raises(ValueError, match="DEMONSTRACAO_DATABASE_URL é obrigatória"):
        recarregar()


def test_url_igual_recusa_antes_da_conexao(monkeypatch):
    url = "postgresql+psycopg://usuario:senha@localhost:5432/real"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", url)
    monkeypatch.setattr(banco, "criar_engine", lambda *_: pytest.fail("abriu o banco"))
    with pytest.raises(ValueError, match="deve ser diferente de DATABASE_URL"):
        recarregar()


def test_conexao_usa_somente_a_url_da_demonstracao(monkeypatch):
    real = "postgresql+psycopg://usuario:senha@localhost:5432/real"
    demo = "postgresql+psycopg://usuario:senha@localhost:5432/demo"
    monkeypatch.setenv("DATABASE_URL", real)
    monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", demo)
    urls = []
    monkeypatch.setattr(banco, "criar_engine", lambda url: urls.append(url))
    banco.criar_engine_demonstracao()
    assert urls == [demo]


def test_recarga_substitui_tudo_e_reconta_datas(monkeypatch):
    url = getenv("DATABASE_TEST_URL")
    if not url:
        pytest.skip("Defina DATABASE_TEST_URL para rodar os testes PostgreSQL.")
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://falso@localhost/real")
    monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", url)
    engine = criar_engine(url)
    primeiro = datetime(2026, 1, 2, 12, tzinfo=UTC)
    segundo = primeiro + timedelta(days=1)
    try:
        assert recarregar(agora=primeiro) == len(EXEMPLOS) + len(CONVERSAS)
        assert recarregar(agora=segundo) == len(EXEMPLOS) + len(CONVERSAS)
        with engine.connect() as conexao:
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
        with engine.begin() as conexao:
            tabelas = [
                nome
                for nome in inspect(conexao).get_table_names()
                if nome != "alembic_version"
            ]
            nomes = ", ".join(conexao.dialect.identifier_preparer.quote(n) for n in tabelas)
            conexao.execute(text(f"TRUNCATE TABLE {nomes} RESTART IDENTITY CASCADE"))
        engine.dispose()


def test_script_e_uma_casca_sem_copia_dos_exemplos():
    script = Path(__file__).resolve().parents[2] / "docs/demo/dados_de_exemplo.py"
    texto = script.read_text()
    assert "from app.demonstracao.recarga import principal" in texto
    assert "EXEMPLOS =" not in texto
