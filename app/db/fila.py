"""Operações de reserva usadas antes do processamento de um ticket."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import DURACAO_RESERVA_SEGUNDOS, MAXIMO_TENTATIVAS
from app.db.modelos import Ticket
from app.formatos import StatusTicket


def _pendentes_elegiveis(instante: datetime):
    """A condição de elegibilidade da fila, em um lugar só.

    Ela é usada duas vezes aqui e uma terceira no worker, quando o teto diário da
    IA impede a reserva mas não pode impedir o encaminhamento dos esgotados.
    Repetir a condição deixaria uma cópia envelhecer sem ninguém notar.
    """
    return (
        Ticket.status == StatusTicket.PENDENTE,
        Ticket.proxima_tentativa_em <= instante,
    )


def encaminhar_esgotados(sessao: Session, *, agora: datetime | None = None) -> int:
    """Manda para revisão manual o pendente que já gastou as três tentativas.

    Não há chamada à IA neste caminho, então ele roda mesmo quando o teto diário
    não deixa reservar: um limite de cota não pode segurar uma transição que não
    gasta cota.
    """
    instante = datetime.now(UTC) if agora is None else agora
    ids_esgotados = (
        select(Ticket.id)
        .where(*_pendentes_elegiveis(instante), Ticket.tentativas >= MAXIMO_TENTATIVAS)
        .with_for_update(skip_locked=True)
    )
    return sessao.execute(
        update(Ticket)
        .where(Ticket.id.in_(ids_esgotados))
        .values(status=StatusTicket.REVISAO_MANUAL)
    ).rowcount


def reservar_proximo_ticket(
    sessao: Session, *, agora: datetime | None = None
) -> Ticket | None:
    """Reserve na transação do chamador, que deve terminar antes da chamada à IA."""
    instante = datetime.now(UTC) if agora is None else agora
    encaminhar_esgotados(sessao, agora=instante)

    ticket = sessao.scalar(
        select(Ticket)
        .where(*_pendentes_elegiveis(instante), Ticket.tentativas < MAXIMO_TENTATIVAS)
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
