"""Limite transacional da reserva de tickets pelo worker."""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.config import MAXIMO_TENTATIVAS, Configuracao
from app.db.fila import reservar_proximo_ticket
from app.db.modelos import TentativaIA, Ticket
from app.formatos import StatusTicket

PACIFICO = ZoneInfo("America/Los_Angeles")
# Trava de transação exclusiva para a conta e a reserva do orçamento global.
TRAVA_TETO_IA = 34_400


@dataclass(frozen=True)
class ReservaTicket:
    ticket_id: int
    mensagem: str
    tentativa: int
    expira_em: datetime


def reservar_ticket(
    sessoes: sessionmaker[Session],
    *,
    agora: datetime | None = None,
    configuracao: Configuracao | None = None,
) -> ReservaTicket | None:
    """Confirma a recuperação e a reserva antes de devolver o resultado ao worker.

    Ao retornar None, a saída normal do contexto também confirma a transação
    e preserva o encaminhamento para revisão manual das reservas esgotadas.
    """
    with sessoes.begin() as sessao:
        # Um segundo worker não pode conferir o saldo antes de a primeira
        # reserva estar visível. Se a trava estiver ocupada, consulta de novo
        # no próximo ciclo sem gastar tentativa alguma.
        if not sessao.scalar(select(func.pg_try_advisory_xact_lock(TRAVA_TETO_IA))):
            return None
        instante = agora or sessao.scalar(select(func.clock_timestamp()))
        data_pacifico = instante.astimezone(PACIFICO).date()
        inicio = datetime.combine(data_pacifico, time.min, PACIFICO).astimezone(UTC)
        fim = datetime.combine(
            data_pacifico + timedelta(days=1), time.min, PACIFICO
        ).astimezone(UTC)
        chamadas = sessao.scalar(
            select(func.count(TentativaIA.id)).where(
                TentativaIA.criado_em >= inicio,
                TentativaIA.criado_em < fim,
            )
        )
        reservas = sessao.scalar(
            select(func.count(Ticket.id)).where(
                Ticket.status == StatusTicket.PENDENTE,
                Ticket.proxima_tentativa_em > instante,
                Ticket.tentativas < MAXIMO_TENTATIVAS,
            )
        )
        teto = (configuracao or Configuracao()).ia_teto_diario_chamadas
        if chamadas + 2 * reservas + 2 > teto:
            # O teto impede chamadas novas, mas não pode segurar a transição
            # de quem já consumiu as três tentativas. Repete aqui a recuperação
            # da fila, que em situação normal ocorre ao reservar_proximo_ticket.
            esgotados = (
                select(Ticket.id)
                .where(
                    Ticket.status == StatusTicket.PENDENTE,
                    Ticket.proxima_tentativa_em <= instante,
                    Ticket.tentativas >= MAXIMO_TENTATIVAS,
                )
                .with_for_update(skip_locked=True)
            )
            sessao.execute(
                update(Ticket)
                .where(Ticket.id.in_(esgotados))
                .values(status=StatusTicket.REVISAO_MANUAL)
            )
            return None
        ticket = reservar_proximo_ticket(sessao, agora=instante)
        if ticket is None:
            return None

        return ReservaTicket(
            ticket_id=ticket.id,
            mensagem=ticket.mensagem,
            tentativa=ticket.tentativas,
            expira_em=ticket.proxima_tentativa_em,
        )
