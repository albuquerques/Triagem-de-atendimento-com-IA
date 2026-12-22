"""Operações de reserva usadas antes do processamento de um ticket."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import DURACAO_RESERVA_SEGUNDOS, MAXIMO_TENTATIVAS
from app.db.modelos import Ticket
from app.formatos import StatusTicket


def reservar_proximo_ticket(
    sessao: Session, *, agora: datetime | None = None
) -> Ticket | None:
    """Reserve na transação do chamador, que deve terminar antes da chamada à IA."""
    instante = datetime.now(UTC) if agora is None else agora
    pendentes_elegiveis = (
        Ticket.status == StatusTicket.PENDENTE,
        Ticket.proxima_tentativa_em <= instante,
    )
    ids_esgotados = (
        select(Ticket.id)
        .where(*pendentes_elegiveis, Ticket.tentativas >= MAXIMO_TENTATIVAS)
        .with_for_update(skip_locked=True)
    )
    sessao.execute(
        update(Ticket)
        .where(Ticket.id.in_(ids_esgotados))
        .values(status=StatusTicket.REVISAO_MANUAL)
    )

    ticket = sessao.scalar(
        select(Ticket)
        .where(*pendentes_elegiveis, Ticket.tentativas < MAXIMO_TENTATIVAS)
        .order_by(Ticket.proxima_tentativa_em, Ticket.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if ticket is None:
        return None

    ticket.tentativas += 1
    ticket.proxima_tentativa_em = instante + timedelta(seconds=DURACAO_RESERVA_SEGUNDOS)
    sessao.flush()
    return ticket
