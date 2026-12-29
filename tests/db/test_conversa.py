"""A tabela `mensagens` e os índices que barram duplicata.

As restrições existem porque a conversa é escrita por dois lados: a API grava a
resposta do atendente e o processo do Telegram grava o que chega do cliente. Um
deles sozinho poderia cuidar disso em Python; os dois ao mesmo tempo, não.

Os testes de concorrência usam duas conexões de verdade. A primeira segura a
linha sem confirmar, a segunda esbarra no índice com prazo curto de espera, e
depois da confirmação da primeira a segunda é recusada de vez.
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.db.modelos import Mensagem, Ticket
from app.formatos import AutorMensagem, CanalTicket, EstadoDeEnvio, StatusTicket

CHAT = 4242
RESOLUCAO = datetime(2026, 12, 1, tzinfo=UTC)
ESPERA_CURTA = "SET LOCAL lock_timeout = '250ms'"


def _ticket_do_telegram(chat: int = CHAT, **campos) -> Ticket:
    return Ticket(
        nome="Cliente do bot",
        mensagem="Não consigo abrir a aula de ontem.",
        canal=CanalTicket.TELEGRAM,
        telegram_chat_id=chat,
        **campos,
    )


def _do_cliente(ticket_id: int, message_id: int) -> Mensagem:
    return Mensagem(
        ticket_id=ticket_id,
        autor=AutorMensagem.CLIENTE,
        texto="Alguém pode ver isso?",
        telegram_chat_id=CHAT,
        telegram_message_id=message_id,
    )


def _do_atendente(ticket_id: int, chave) -> Mensagem:
    return Mensagem(
        ticket_id=ticket_id,
        autor=AutorMensagem.ATENDENTE,
        texto="Já estamos verificando.",
        telegram_chat_id=CHAT,
        chave_envio=chave,
        envio_estado=EstadoDeEnvio.PENDENTE,
    )


@pytest.fixture
def duas_sessoes(banco_teste):
    """Duas sessões em conexões separadas, como dois processos do sistema.

    Elas confirmam de verdade, então a limpeza no fim é por TRUNCATE: o
    `savepoint` das outras suítes não alcança o que outra conexão confirmou.
    """
    with (
        banco_teste.connect() as uma,
        banco_teste.connect() as outra,
        Session(bind=uma) as primeira,
        Session(bind=outra) as segunda,
    ):
        try:
            yield primeira, segunda
        finally:
            primeira.rollback()
            segunda.rollback()
            with banco_teste.begin() as limpeza:
                limpeza.execute(
                    text(
                        # `classificacao_artigos` aponta para `classificacoes`,
                        # então entra junto: o PostgreSQL recusa truncar uma
                        # tabela referenciada sem a que a referencia.
                        "TRUNCATE mensagens, tentativas_ia,"
                        " classificacao_artigos, classificacoes,"
                        " tickets RESTART IDENTITY"
                    )
                )


def test_o_mesmo_chat_nao_abre_dois_tickets_ao_mesmo_tempo(duas_sessoes):
    primeira, segunda = duas_sessoes
    primeira.add(_ticket_do_telegram())
    primeira.flush()

    segunda.execute(text(ESPERA_CURTA))
    segunda.add(_ticket_do_telegram())
    with pytest.raises(OperationalError, match="lock timeout|LockNotAvailable"):
        segunda.flush()

    segunda.rollback()
    primeira.commit()
    segunda.add(_ticket_do_telegram())
    with pytest.raises(IntegrityError, match="ux_tickets_chat_aberto"):
        segunda.flush()


def test_o_chat_abre_outro_ticket_depois_que_o_anterior_e_resolvido(sessao):
    """O índice é parcial: ele só olha os tickets abertos."""
    resolvido = _ticket_do_telegram(
        status=StatusTicket.CLASSIFICADO, resolvido_em=RESOLUCAO
    )
    sessao.add(resolvido)
    sessao.flush()

    sessao.add(_ticket_do_telegram())
    sessao.flush()

    assert sessao.query(Ticket).count() == 2


def test_a_mesma_mensagem_do_telegram_so_entra_uma_vez(duas_sessoes):
    primeira, segunda = duas_sessoes
    ticket = _ticket_do_telegram()
    primeira.add(ticket)
    primeira.flush()
    ticket_id = ticket.id
    primeira.add(_do_cliente(ticket_id, 101))
    primeira.flush()

    segunda.execute(text(ESPERA_CURTA))
    segunda.add(_do_cliente(ticket_id, 101))
    with pytest.raises(OperationalError, match="lock timeout|LockNotAvailable"):
        segunda.flush()

    segunda.rollback()
    primeira.commit()
    segunda.add(_do_cliente(ticket_id, 101))
    with pytest.raises(IntegrityError, match="ux_mensagens_telegram"):
        segunda.flush()


def test_a_mesma_chave_de_envio_so_grava_uma_mensagem(duas_sessoes):
    primeira, segunda = duas_sessoes
    ticket = _ticket_do_telegram()
    primeira.add(ticket)
    primeira.commit()
    chave = uuid4()
    primeira.add(_do_atendente(ticket.id, chave))
    primeira.flush()

    segunda.execute(text(ESPERA_CURTA))
    segunda.add(_do_atendente(ticket.id, chave))
    with pytest.raises(OperationalError, match="lock timeout|LockNotAvailable"):
        segunda.flush()

    segunda.rollback()
    primeira.commit()
    segunda.add(_do_atendente(ticket.id, chave))
    with pytest.raises(IntegrityError, match="ux_mensagens_chave_envio"):
        segunda.flush()


@pytest.mark.parametrize(
    ("campos", "restricao"),
    [
        ({"canal": CanalTicket.TELEGRAM}, "ck_tickets_canal_telegram"),
        (
            {"canal": CanalTicket.FORMULARIO, "email": None},
            "ck_tickets_canal_formulario",
        ),
        (
            {
                "canal": CanalTicket.FORMULARIO,
                "email": "ana@exemplo.test",
                "telegram_chat_id": CHAT,
            },
            "ck_tickets_canal_formulario",
        ),
    ],
)
def test_o_banco_exige_o_que_cada_canal_precisa(sessao, campos, restricao):
    sessao.add(Ticket(nome="Cliente", mensagem="Oi", **campos))

    with pytest.raises(IntegrityError, match=restricao):
        sessao.flush()


@pytest.mark.parametrize(
    ("campos", "restricao"),
    [
        ({"texto": "   "}, "ck_mensagens_texto"),
        ({"texto": "a" * 4097}, "ck_mensagens_texto"),
        (
            {"autor": AutorMensagem.CLIENTE, "envio_estado": EstadoDeEnvio.PENDENTE},
            "ck_mensagens_envio_do_cliente",
        ),
        (
            {"envio_estado": EstadoDeEnvio.PENDENTE, "chave_envio": None},
            "ck_mensagens_envio_com_chave",
        ),
        ({"telegram_message_id": 7}, "ck_mensagens_telegram_par"),
    ],
)
def test_o_banco_recusa_mensagem_incoerente(sessao, campos, restricao):
    ticket = _ticket_do_telegram()
    sessao.add(ticket)
    sessao.flush()
    padrao = {
        "ticket_id": ticket.id,
        "autor": AutorMensagem.ATENDENTE,
        "texto": "Já estamos verificando.",
        "chave_envio": uuid4(),
        "envio_estado": EstadoDeEnvio.PENDENTE,
    }
    sessao.add(Mensagem(**{**padrao, **campos}))

    with pytest.raises(IntegrityError, match=restricao):
        sessao.flush()
