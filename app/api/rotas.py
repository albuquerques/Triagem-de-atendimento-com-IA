"""Rotas JSON da API. Todas ficam sob o prefixo /api."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.consultas import tickets_do_painel
from app.api.dependencias import SessaoDaApi
from app.api.esquemas import (
    FiltrosDoPainel,
    NovoTicket,
    TicketCriado,
    TicketDaLista,
)
from app.db.modelos import Ticket

roteador = APIRouter(prefix="/api")


@roteador.get("/saude")
def verificar_api() -> dict[str, str]:
    return {"status": "ok"}


@roteador.post("/tickets", status_code=status.HTTP_201_CREATED)
def criar_ticket(dados: NovoTicket, sessao: SessaoDaApi) -> TicketCriado:
    """Grava o ticket como pendente e confirma o envio.

    A classificação fica a cargo do worker, que lê a fila depois. Por isso a
    confirmação não chama a IA e não muda se ela estiver indisponível.
    """
    ticket = Ticket(nome=dados.nome, email=dados.email, mensagem=dados.mensagem)
    sessao.add(ticket)
    sessao.flush()
    # Lê o status e a data que o banco preencheu, para confirmar o que ficou gravado.
    sessao.refresh(ticket)
    sessao.commit()
    return TicketCriado.model_validate(ticket)


@roteador.get("/tickets")
def listar_tickets(
    filtros: Annotated[FiltrosDoPainel, Query()], sessao: SessaoDaApi
) -> Sequence[TicketDaLista]:
    """Lista os tickets do painel no recorte pedido.

    Sem filtro de resolução, a lista traz só os abertos, que são os tickets com
    `resolvido_em` nulo. Os filtros se combinam.
    """
    return tickets_do_painel(sessao, filtros)
