from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.config import Configuracao
from app.db.modelos import TentativaIA, Ticket
from app.formatos import StatusTicket
from app.ia.contrato import RespostaInvalida
from app.ia.falso import ClienteIAFalso
from app.worker import fila
from app.worker.fila import reservar_ticket
from app.worker.processamento import processar_ticket

PACIFICO = ZoneInfo("America/Los_Angeles")


def registrar_chamadas(sessoes, ticket_id, instantes):
    with sessoes.begin() as sessao:
        sessao.add_all(
            TentativaIA(ticket_id=ticket_id, resultado="sucesso", criado_em=instante)
            for instante in instantes
        )


def test_teto_registra_uma_linha_por_dia_sem_dados_do_cliente(
    sessoes, criar_ticket, caplog, monkeypatch
):
    ticket_id = criar_ticket()
    agora = datetime(2026, 1, 2, 2, tzinfo=ZoneInfo("America/Fortaleza"))
    registrar_chamadas(sessoes, ticket_id, [agora])
    monkeypatch.setattr(fila, "_ultimo_dia_avisado", None)
    config = Configuracao(ia_teto_diario_chamadas=2)

    for _ in range(2):
        assert reservar_ticket(sessoes, agora=agora, configuracao=config) is None

    avisos = [r.getMessage() for r in caplog.records if r.name == fila.__name__]
    assert avisos == [
        (
            "Teto diário da IA atingido: teto=2 dia=2026-01-01 "
            "(America/Los_Angeles)"
        )
    ]


def test_teto_nao_reserva_e_renovacao_preserva_tentativas(sessoes, criar_ticket):
    ticket_id = criar_ticket()
    agora = datetime.now(UTC)
    inicio = agora.astimezone(PACIFICO).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    ontem = (inicio - timedelta(hours=1)).astimezone(UTC)
    registrar_chamadas(sessoes, ticket_id, [ontem] * 3)
    config = Configuracao(ia_teto_diario_chamadas=4)
    assert (
        reservar_ticket(
            sessoes, agora=ontem + timedelta(minutes=1), configuracao=config
        )
        is None
    )
    with sessoes() as sessao:
        ticket = sessao.get(Ticket, ticket_id)
        assert ticket.status == StatusTicket.PENDENTE
        assert ticket.tentativas == 0
    reserva = reservar_ticket(sessoes, agora=agora, configuracao=config)
    assert reserva is not None
    assert reserva.tentativa == 1
    cliente = ClienteIAFalso()
    processar_ticket(sessoes, cliente, config, reserva)
    with sessoes() as sessao:
        assert sessao.get(Ticket, ticket_id).status == StatusTicket.CLASSIFICADO
        assert sessao.get(Ticket, ticket_id).tentativas == 1


def test_repeticao_invalida_conta_duas_chamadas(sessoes, criar_ticket):
    primeiro = criar_ticket()
    segundo = criar_ticket()
    config = Configuracao(ia_teto_diario_chamadas=3)
    reserva = reservar_ticket(sessoes, configuracao=config)
    assert reserva.ticket_id == primeiro
    processar_ticket(sessoes, ClienteIAFalso([RespostaInvalida()]), config, reserva)
    with sessoes() as sessao:
        assert sessao.scalar(select(func.count(TentativaIA.id))) == 2
    assert reservar_ticket(sessoes, configuracao=config) is None
    with sessoes() as sessao:
        assert sessao.get(Ticket, segundo).tentativas == 0


def test_uma_chamada_livre_nao_basta(sessoes, criar_ticket):
    ticket_id = criar_ticket()
    registrar_chamadas(sessoes, ticket_id, [datetime.now(UTC)])
    assert (
        reservar_ticket(sessoes, configuracao=Configuracao(ia_teto_diario_chamadas=2))
        is None
    )
    with sessoes() as sessao:
        assert sessao.get(Ticket, ticket_id).tentativas == 0


def test_teto_batido_encaminha_esgotado_sem_reservar_pendente(sessoes, criar_ticket):
    esgotado = criar_ticket()
    disponivel = criar_ticket()
    agora = datetime.now(UTC)
    with sessoes.begin() as sessao:
        sessao.get(Ticket, esgotado).tentativas = 3
    registrar_chamadas(sessoes, esgotado, [agora])

    assert (
        reservar_ticket(
            sessoes, agora=agora, configuracao=Configuracao(ia_teto_diario_chamadas=2)
        )
        is None
    )
    with sessoes() as sessao:
        ticket_esgotado = sessao.get(Ticket, esgotado)
        ticket_disponivel = sessao.get(Ticket, disponivel)
        assert ticket_esgotado.status == StatusTicket.REVISAO_MANUAL
        assert ticket_esgotado.tentativas == 3
        assert ticket_disponivel.status == StatusTicket.PENDENTE
        assert ticket_disponivel.tentativas == 0


def test_reservas_futuras_e_esgotadas(sessoes, criar_ticket):
    atual = criar_ticket()
    futuro = criar_ticket()
    agora = datetime.now(UTC)
    with sessoes.begin() as sessao:
        ticket = sessao.get(Ticket, futuro)
        ticket.proxima_tentativa_em = agora + timedelta(minutes=5)
        ticket.tentativas = 1
    config = Configuracao(ia_teto_diario_chamadas=2)
    assert reservar_ticket(sessoes, agora=agora, configuracao=config) is None
    with sessoes.begin() as sessao:
        sessao.get(Ticket, futuro).tentativas = 3
    assert reservar_ticket(sessoes, agora=agora, configuracao=config).ticket_id == atual


def test_corte_do_pacifico_inclui_duas_da_manha_de_fortaleza(sessoes, criar_ticket):
    ticket_id = criar_ticket()
    fortaleza = ZoneInfo("America/Fortaleza")
    chamada = datetime(2026, 1, 2, 2, tzinfo=fortaleza).astimezone(UTC)
    registrar_chamadas(sessoes, ticket_id, [chamada])
    config = Configuracao(ia_teto_diario_chamadas=2)
    # A meia-noite local já passou, mas ainda é 1º de janeiro no Pacífico.
    assert (
        reservar_ticket(
            sessoes, agora=chamada + timedelta(minutes=1), configuracao=config
        )
        is None
    )
    with sessoes() as sessao:
        assert sessao.get(Ticket, ticket_id).tentativas == 0
    renovacao = datetime(2026, 1, 2, 8, tzinfo=UTC)
    assert reservar_ticket(sessoes, agora=renovacao, configuracao=config) is not None
