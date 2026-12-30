"""Apaga e repõe os dados fictícios com datas relativas à carga."""

from datetime import UTC, datetime

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.demonstracao.banco import (
    criar_engine_demonstracao,
    validar_banco_demonstracao,
)
from app.demonstracao.dados import povoar


def recarregar(*, agora: datetime | None = None) -> int:
    """Recarrega em uma transação; a trava da URL vem antes da conexão."""
    banco = criar_engine_demonstracao()
    try:
        with banco.begin() as conexao:
            validar_banco_demonstracao(conexao)
            tabelas = [
                nome
                for nome in inspect(conexao).get_table_names()
                if nome != "alembic_version"
            ]
            if tabelas:
                preparador = conexao.dialect.identifier_preparer
                nomes = ", ".join(preparador.quote(nome) for nome in tabelas)
                conexao.execute(text(f"TRUNCATE TABLE {nomes} RESTART IDENTITY CASCADE"))
            with Session(bind=conexao) as sessao:
                return povoar(sessao, agora or datetime.now(UTC))
    finally:
        banco.dispose()


def principal() -> int:
    try:
        quantidade = recarregar()
    except ValueError as erro:
        raise SystemExit(str(erro)) from erro
    print(f"{quantidade} tickets fictícios recarregados na demonstração.")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
