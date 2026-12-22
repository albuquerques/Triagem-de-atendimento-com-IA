"""Limite transacional da reserva de tickets pelo worker."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session, sessionmaker

from app.db.fila import reservar_proximo_ticket


@dataclass(frozen=True)
class ReservaTicket:
    ticket_id: int
    mensagem: str
    tentativa: int
    expira_em: datetime


def reservar_ticket(
    sessoes: sessionmaker[Session], *, agora: datetime | None = None
) -> ReservaTicket | None:
    """Confirma a recuperação e a reserva antes de devolver o resultado ao worker.

    Ao retornar None, a saída normal do contexto também confirma a transação
    e preserva o encaminhamento para revisão manual das reservas esgotadas.
    """
    with sessoes.begin() as sessao:
        ticket = reservar_proximo_ticket(sessao, agora=agora)
        if ticket is None:
            return None

        return ReservaTicket(
            ticket_id=ticket.id,
            mensagem=ticket.mensagem,
            tentativa=ticket.tentativas,
            expira_em=ticket.proxima_tentativa_em,
        )
