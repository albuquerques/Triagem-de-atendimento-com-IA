from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.config import DURACAO_RESERVA_SEGUNDOS, MAXIMO_TENTATIVAS
from app.db.fila import reservar_proximo_ticket
from app.db.modelos import TentativaIA, Ticket
from app.formatos import StatusTicket

AGORA = datetime(2026, 1, 1, tzinfo=UTC)
PRAZO_RESERVA = timedelta(seconds=DURACAO_RESERVA_SEGUNDOS)


def test_queda_na_terceira_reserva_leva_a_revisao_sem_quarta_tentativa(sessao):
    ticket = Ticket(
        nome="Cliente fictício",
        email="cliente@example.test",
        mensagem="Preciso de ajuda",
        proxima_tentativa_em=AGORA,
    )
    sessao.add(ticket)
    sessao.flush()

    instante = AGORA
    for tentativa in range(1, MAXIMO_TENTATIVAS + 1):
        reservado = reservar_proximo_ticket(sessao, agora=instante)

        assert reservado is ticket
        assert ticket.tentativas == tentativa
        assert ticket.proxima_tentativa_em == instante + PRAZO_RESERVA
        assert reservar_proximo_ticket(sessao, agora=instante) is None
        assert ticket.status == StatusTicket.PENDENTE
        instante += PRAZO_RESERVA

    assert reservar_proximo_ticket(sessao, agora=instante) is None
    sessao.refresh(ticket)

    assert ticket.status == StatusTicket.REVISAO_MANUAL
    assert ticket.tentativas == MAXIMO_TENTATIVAS
    assert sessao.scalar(
        select(func.count()).select_from(TentativaIA).where(TentativaIA.ticket_id == ticket.id)
    ) == 0


def test_classificacao_manual_prevalece_quando_reserva_expira(sessao):
    ticket = Ticket(
        nome="Cliente fictício",
        email="cliente@example.test",
        mensagem="Correção manual",
        status=StatusTicket.CLASSIFICADO,
        tentativas=MAXIMO_TENTATIVAS,
        proxima_tentativa_em=AGORA,
    )
    sessao.add(ticket)

    assert reservar_proximo_ticket(sessao, agora=AGORA) is None
    sessao.refresh(ticket)

    assert ticket.status == StatusTicket.CLASSIFICADO
