from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.orm import sessionmaker

from app.db.modelos import TentativaIA, Ticket
from app.formatos import StatusTicket
from app.worker.fila import ReservaTicket, reservar_ticket

AGORA = datetime(2026, 1, 1, tzinfo=UTC)
PRAZO_RESERVA = timedelta(minutes=5)
MENSAGEM = "Preciso de ajuda"


@pytest.mark.parametrize(
    "quantidade_tickets", [1, 2], ids=["unico-ticket", "dois-tickets"]
)
def test_workers_concorrentes_nao_reservam_o_mesmo_ticket(
    banco_worker, sessoes, criar_ticket, quantidade_tickets
):
    tickets = [criar_ticket() for _ in range(quantidade_tickets)]
    reservas_esperadas = [
        ReservaTicket(ticket_id, MENSAGEM, 1, AGORA + PRAZO_RESERVA)
        for ticket_id in tickets
    ]
    sessoes_concorrente = sessionmaker(banco_worker)
    reservas_concorrentes = []

    # A segunda conexão tenta reservar enquanto a primeira ainda mantém o lock.
    @event.listens_for(sessoes, "before_commit", once=True)
    def reservar_antes_do_primeiro_commit(_sessao):
        reservas_concorrentes.append(reservar_ticket(sessoes_concorrente, agora=AGORA))

    primeira = reservar_ticket(sessoes, agora=AGORA)

    assert primeira == reservas_esperadas[0]
    # A trava global impede a segunda conferência até a primeira confirmar.
    assert reservas_concorrentes == [None]
    segunda_esperada = reservas_esperadas[1] if quantidade_tickets == 2 else None
    assert reservar_ticket(sessoes_concorrente, agora=AGORA) == segunda_esperada
    assert reservar_ticket(sessoes_concorrente, agora=AGORA) is None
    with sessoes() as sessao:
        tentativas_gravadas = sessao.scalars(select(Ticket.tentativas)).all()
        assert tentativas_gravadas == [1] * quantidade_tickets


def test_queda_consome_tentativa_e_ticket_volta_apos_vencimento(sessoes, criar_ticket):
    ticket_id = criar_ticket()

    primeira = reservar_ticket(sessoes, agora=AGORA)
    assert primeira == ReservaTicket(ticket_id, MENSAGEM, 1, AGORA + PRAZO_RESERVA)

    with sessoes() as sessao:
        ticket = sessao.get(Ticket, ticket_id)
        assert ticket is not None
        assert ticket.status == StatusTicket.PENDENTE
        assert ticket.tentativas == 1
        assert ticket.proxima_tentativa_em == primeira.expira_em

    antes_do_vencimento = primeira.expira_em - timedelta(seconds=1)
    assert reservar_ticket(sessoes, agora=antes_do_vencimento) is None
    assert reservar_ticket(sessoes, agora=primeira.expira_em) == ReservaTicket(
        ticket_id, MENSAGEM, 2, AGORA + 2 * PRAZO_RESERVA
    )


def test_terceira_reserva_vencida_vai_para_revisao_sem_chamada_ia(
    sessoes, criar_ticket
):
    ticket_id = criar_ticket()

    for tentativa in (1, 2, 3):
        instante = AGORA + (tentativa - 1) * PRAZO_RESERVA
        assert reservar_ticket(sessoes, agora=instante) == ReservaTicket(
            ticket_id, MENSAGEM, tentativa, instante + PRAZO_RESERVA
        )

    vencimento = AGORA + 3 * PRAZO_RESERVA
    assert reservar_ticket(sessoes, agora=vencimento - timedelta(seconds=1)) is None
    with sessoes() as sessao:
        ticket = sessao.get(Ticket, ticket_id)
        assert ticket is not None
        assert ticket.status == StatusTicket.PENDENTE

    assert reservar_ticket(sessoes, agora=vencimento) is None
    with sessoes() as sessao:
        ticket = sessao.get(Ticket, ticket_id)
        assert ticket is not None
        assert ticket.status == StatusTicket.REVISAO_MANUAL
        assert ticket.tentativas == 3
        assert sessao.scalar(select(func.count()).select_from(TentativaIA)) == 0
