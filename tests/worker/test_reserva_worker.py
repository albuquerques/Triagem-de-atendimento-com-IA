from datetime import UTC, datetime, timedelta
from os import getenv
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import event, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db.conexao import criar_engine
from app.db.modelos import TentativaIA, Ticket
from app.formatos import StatusTicket
from app.worker.fila import ReservaTicket, reservar_ticket

AGORA = datetime(2026, 1, 1, tzinfo=UTC)
PRAZO_RESERVA = timedelta(minutes=5)
MENSAGEM = "Preciso de ajuda"


@pytest.fixture
def banco_worker():
    url = getenv("DATABASE_TEST_URL")
    if not url:
        pytest.skip("Defina DATABASE_TEST_URL para rodar os testes PostgreSQL.")

    esquema = f"teste_worker_{uuid4().hex}"
    url_base = make_url(url)
    opcoes = (
        *url_base.normalized_query.get("options", ()),
        f"-c search_path={esquema} -c lock_timeout=2000",
    )
    url_worker = url_base.update_query_dict({"options": " ".join(opcoes)})
    banco_base = criar_engine(url)
    try:
        with banco_base.begin() as conexao:
            conexao.execute(CreateSchema(esquema))
        try:
            config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
            config.attributes["database_url"] = url_worker
            command.upgrade(config, "head")
            banco = criar_engine(url_worker)
            try:
                yield banco
            finally:
                banco.dispose()
        finally:
            with banco_base.begin() as conexao:
                conexao.execute(DropSchema(esquema, cascade=True))
    finally:
        banco_base.dispose()


@pytest.fixture
def sessoes(banco_worker):
    return sessionmaker(banco_worker)


@pytest.fixture
def criar_ticket(sessoes):
    def criar():
        with sessoes.begin() as sessao:
            ticket = Ticket(
                nome="Cliente fictício",
                email="cliente@example.test",
                mensagem=MENSAGEM,
                proxima_tentativa_em=AGORA,
            )
            sessao.add(ticket)
            sessao.flush()
            return ticket.id

    return criar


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
    segunda_esperada = reservas_esperadas[1] if quantidade_tickets == 2 else None
    sessoes_concorrente = sessionmaker(banco_worker)
    reservas_concorrentes = []

    # A segunda conexão tenta reservar enquanto a primeira ainda mantém o lock.
    @event.listens_for(sessoes, "before_commit", once=True)
    def reservar_antes_do_primeiro_commit(_sessao):
        reservas_concorrentes.append(reservar_ticket(sessoes_concorrente, agora=AGORA))

    primeira = reservar_ticket(sessoes, agora=AGORA)

    assert primeira == reservas_esperadas[0]
    assert reservas_concorrentes == [segunda_esperada]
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
