"""A subida da demonstração: a trava vem antes de qualquer escrita.

A migração é escrita como qualquer outra. Apontada para um banco de outro nome, a
subida migrava e **só depois** recusava: o banco alheio ficava com o esquema
inteiro criado, e a mensagem de recusa chegava tarde demais para significar
alguma coisa. Estes testes prendem a ordem — conferir, depois escrever.
"""

import pytest
from sqlalchemy import inspect

from app.db.conexao import criar_engine
from app.demonstracao import servir
from app.demonstracao.dados import CONVERSAS, EXEMPLOS


def _tabelas(url: str) -> set[str]:
    banco = criar_engine(url)
    try:
        with banco.connect() as conexao:
            return set(inspect(conexao).get_table_names())
    finally:
        banco.dispose()


def test_banco_recusado_nao_e_migrado(banco_alheio, monkeypatch):
    """`alembic_version` nem chega a existir: nada foi escrito antes do não."""
    monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", banco_alheio)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(
        servir.uvicorn, "run", lambda *_, **__: pytest.fail("a demonstração subiu")
    )

    antes = _tabelas(banco_alheio)
    with pytest.raises(ValueError, match="deve terminar em _demonstracao"):
        servir.principal()

    assert antes == set(), "o banco de apoio precisa começar vazio"
    assert _tabelas(banco_alheio) == set()


def test_banco_igual_ao_real_nao_e_migrado(bancos_de_teste, monkeypatch):
    """O outro lado da trava: o mesmo banco escrito de outro jeito."""
    _real, demo = bancos_de_teste
    monkeypatch.setenv("DATABASE_URL", demo)
    monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", demo)
    monkeypatch.setattr(
        servir, "migrar", lambda *_: pytest.fail("migrou antes de conferir")
    )
    monkeypatch.setattr(
        servir.uvicorn, "run", lambda *_, **__: pytest.fail("a demonstração subiu")
    )

    with pytest.raises(ValueError, match="mesmo banco de DATABASE_URL"):
        servir.principal()


def test_com_banco_proprio_migra_carrega_e_sobe(bancos_de_teste, monkeypatch):
    """A ordem nova não pode ter quebrado o caminho que funciona."""
    real, demo = bancos_de_teste
    monkeypatch.setenv("DATABASE_URL", real)
    monkeypatch.setenv("DEMONSTRACAO_DATABASE_URL", demo)
    migrados: list[str] = []
    monkeypatch.setattr(servir, "migrar", migrados.append)
    subiu: list[str] = []
    monkeypatch.setattr(servir.uvicorn, "run", lambda alvo, **_: subiu.append(alvo))

    assert servir.principal() == 0

    assert migrados == [demo]
    assert subiu == ["app.main:app"]
    banco = criar_engine(demo)
    try:
        with banco.connect() as conexao:
            carregados = conexao.exec_driver_sql("SELECT count(*) FROM tickets")
            assert carregados.scalar() == len(EXEMPLOS) + len(CONVERSAS)
    finally:
        banco.dispose()
