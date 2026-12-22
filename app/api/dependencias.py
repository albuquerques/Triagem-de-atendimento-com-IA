"""Dependências das rotas. A sessão de banco vive só durante a requisição."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


def criar_fabrica_de_sessoes(engine: Engine) -> sessionmaker[Session]:
    """Sem expirar no commit, a rota ainda lê o ticket gravado para responder."""
    return sessionmaker(bind=engine, expire_on_commit=False)


def obter_sessao(pedido: Request) -> Iterator[Session]:
    fabrica: sessionmaker[Session] | None = getattr(pedido.app.state, "sessoes", None)
    if fabrica is None:
        raise RuntimeError("O ciclo de vida do app não preparou as sessões do banco.")

    with fabrica() as sessao:
        yield sessao


SessaoDaApi = Annotated[Session, Depends(obter_sessao)]
