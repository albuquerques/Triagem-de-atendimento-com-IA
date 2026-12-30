"""Canal Telegram de ponta a ponta: API, worker e processo do Telegram separados.

O processo do Telegram fala com um servidor HTTP local que imita a API do bot,
por um ponto de entrada de teste que só troca o endereço. O que o cliente recebe
é lido no servidor, não no banco: é a prova de que a mensagem saiu mesmo.
"""

from http import HTTPStatus
from uuid import uuid4

from app.formatos import StatusTicket

CHAT = 77001
PERGUNTA = "Fui cobrada duas vezes da mensalidade deste mês."
RESPOSTA = "Já localizamos a segunda cobrança e pedimos o estorno."


def test_mensagem_recebida_vira_ticket_do_telegram(
    telegram, telegram_falso, esperar_ticket_do_chat, cliente_do_painel, falas_do_cliente
):
    telegram_falso.receber_do_cliente(PERGUNTA, chat=CHAT)
    telegram()

    ticket_id = esperar_ticket_do_chat(CHAT)

    detalhe = cliente_do_painel.get(f"/api/tickets/{ticket_id}").json()
    assert detalhe["canal"] == "telegram"
    assert detalhe["email"] is None
    assert detalhe["nome"] == "Mariana Lopes"
    assert falas_do_cliente(ticket_id) == [PERGUNTA]


def test_a_resposta_do_painel_chega_ao_cliente(
    telegram, telegram_falso, esperar_ticket_do_chat, cliente_do_painel, esperar
):
    """A API enfileira e o processo do Telegram entrega.

    O processo sai do ar antes do envio justamente para separar os dois papéis:
    se a API falasse com o Telegram, a resposta chegaria mesmo sem ninguém para
    entregá-la.
    """
    telegram_falso.receber_do_cliente(PERGUNTA, chat=CHAT)
    processo = telegram()
    ticket_id = esperar_ticket_do_chat(CHAT)
    processo.encerrar()

    envio = cliente_do_painel.post(
        f"/api/tickets/{ticket_id}/mensagens",
        json={"texto": RESPOSTA, "chave": str(uuid4())},
    )
    assert envio.status_code == HTTPStatus.CREATED
    assert envio.json()["envio"]["estado"] == "pendente"
    assert RESPOSTA not in telegram_falso.textos_enviados()

    telegram()

    esperar(
        lambda: RESPOSTA in telegram_falso.textos_enviados(),
        mensagem="A resposta do painel não chegou ao cliente",
    )
    esperar(
        lambda: _estado_da_resposta(cliente_do_painel, ticket_id, RESPOSTA) == "enviado",
        mensagem="O envio da resposta não ficou registrado como entregue",
    )


def test_a_falha_de_envio_fica_registrada_e_pode_ser_reenviada(
    telegram, telegram_falso, esperar_ticket_do_chat, cliente_do_painel, esperar
):
    telegram_falso.receber_do_cliente(PERGUNTA, chat=CHAT)
    telegram()
    ticket_id = esperar_ticket_do_chat(CHAT)
    telegram_falso.perder_resposta = True

    enviada = cliente_do_painel.post(
        f"/api/tickets/{ticket_id}/mensagens",
        json={"texto": RESPOSTA, "chave": str(uuid4())},
    ).json()

    esperar(
        lambda: _estado_da_resposta(cliente_do_painel, ticket_id, RESPOSTA) == "falhou",
        mensagem="A falha do envio não ficou registrada",
    )
    falhada = _fala(cliente_do_painel, ticket_id, RESPOSTA)
    assert "pode ter sido entregue" in falhada["envio"]["erro"]

    telegram_falso.perder_resposta = False
    reenvio = cliente_do_painel.post(
        f"/api/tickets/{ticket_id}/mensagens/{enviada['id']}/reenvio"
    )
    assert reenvio.status_code == HTTPStatus.OK

    esperar(
        lambda: _estado_da_resposta(cliente_do_painel, ticket_id, RESPOSTA) == "enviado",
        mensagem="O reenvio não chegou ao cliente",
    )


def test_a_resposta_perdida_nao_duplica_a_mensagem_para_o_cliente(
    telegram, telegram_falso, esperar_ticket_do_chat, cliente_do_painel, esperar
):
    """Sem resposta do Telegram, o envio pode ter saído: não se tenta de novo."""
    telegram_falso.receber_do_cliente(PERGUNTA, chat=CHAT)
    telegram()
    ticket_id = esperar_ticket_do_chat(CHAT)
    telegram_falso.perder_resposta = True

    cliente_do_painel.post(
        f"/api/tickets/{ticket_id}/mensagens",
        json={"texto": RESPOSTA, "chave": str(uuid4())},
    )
    esperar(
        lambda: _estado_da_resposta(cliente_do_painel, ticket_id, RESPOSTA) == "falhou",
        mensagem="A falha do envio não ficou registrada",
    )

    # Várias voltas do ciclo depois, o servidor continua tendo recebido uma só.
    voltas = telegram_falso.voltas
    esperar(
        lambda: telegram_falso.voltas >= voltas + 3,
        mensagem="O ciclo não completou voltas suficientes para a conferência",
    )
    assert telegram_falso.textos_enviados().count(RESPOSTA) == 1
    assert _fala(cliente_do_painel, ticket_id, RESPOSTA)["envio"]["tentativas"] == 1


def test_duas_mensagens_seguidas_viram_uma_classificacao(
    telegram,
    telegram_falso,
    esperar_ticket_do_chat,
    worker,
    registros,
    esperar_status,
    falas_do_cliente,
    cliente_do_painel,
):
    segunda = "Preciso do estorno ainda este mês, por favor."
    telegram_falso.receber_do_cliente(PERGUNTA, chat=CHAT)
    processo = telegram()
    ticket_id = esperar_ticket_do_chat(CHAT)

    telegram_falso.receber_do_cliente(segunda, chat=CHAT)
    _esperar_falas(falas_do_cliente, ticket_id, 2)
    processo.encerrar()

    # O ticket nasce adiado em 15 s para esperar a continuação do cliente. O
    # teste adianta esse relógio em vez de esperá-lo, como as outras suítes
    # fazem com o prazo da reserva.
    registros.vencer_reserva(ticket_id, tentativas=0)
    worker()

    esperar_status(ticket_id, StatusTicket.CLASSIFICADO)
    assert registros.classificacoes(ticket_id) == ["ia"]
    assert registros.tentativas(ticket_id) == 1
    assert falas_do_cliente(ticket_id) == [PERGUNTA, segunda]
    # As duas falas foram classificadas juntas, em uma chamada só.
    mensagem_da_ia = cliente_do_painel.get(f"/api/tickets/{ticket_id}").json()["mensagem"]
    assert PERGUNTA in mensagem_da_ia
    assert segunda in mensagem_da_ia


def test_a_queda_do_telegram_nao_perde_nem_duplica_a_mensagem_recebida(
    telegram, telegram_falso, esperar_ticket_do_chat, falas_do_cliente, esperar
):
    """A confirmação ao Telegram só sai depois do commit.

    Derrubado antes dela, o processo reencontra a mesma atualização ao voltar. O
    par de chat e id da mensagem é o que impede a segunda gravação.
    """
    telegram_falso.receber_do_cliente(PERGUNTA, chat=CHAT)
    processo = telegram()
    ticket_id = esperar_ticket_do_chat(CHAT)
    assert falas_do_cliente(ticket_id) == [PERGUNTA]

    processo.matar()
    assert not processo.esta_ativo()

    telegram()
    esperar(
        lambda: telegram_falso.pediu_confirmacao.is_set(),
        mensagem="O processo reiniciado não confirmou a atualização",
    )

    assert esperar_ticket_do_chat(CHAT) == ticket_id
    assert falas_do_cliente(ticket_id) == [PERGUNTA]


def test_o_mesmo_chat_nao_abre_dois_tickets_ao_mesmo_tempo(
    telegram, telegram_falso, esperar_ticket_do_chat, falas_do_cliente, banco
):
    telegram_falso.receber_do_cliente(PERGUNTA, chat=CHAT)
    telegram()
    ticket_id = esperar_ticket_do_chat(CHAT)

    telegram_falso.receber_do_cliente("Alguma novidade?", chat=CHAT)
    _esperar_falas(falas_do_cliente, ticket_id, 2)

    assert _tickets_do_chat(banco, CHAT) == [ticket_id]


# Auxiliares de leitura, para os testes dizerem o que conferem.


def _fala(cliente_do_painel, ticket_id: int, texto: str) -> dict | None:
    conversa = cliente_do_painel.get(f"/api/tickets/{ticket_id}").json()["conversa"]
    for mensagem in conversa:
        if mensagem["texto"] == texto:
            return mensagem
    return None


def _estado_da_resposta(cliente_do_painel, ticket_id: int, texto: str) -> str | None:
    mensagem = _fala(cliente_do_painel, ticket_id, texto)
    return mensagem["envio"]["estado"] if mensagem and mensagem["envio"] else None


def _esperar_falas(falas_do_cliente, ticket_id: int, quantas: int) -> None:
    from time import monotonic, sleep

    limite = monotonic() + 15
    while monotonic() < limite:
        if len(falas_do_cliente(ticket_id)) >= quantas:
            return
        sleep(0.02)
    raise AssertionError(f"O ticket {ticket_id} não chegou a {quantas} falas")


def _tickets_do_chat(banco, chat: int) -> list[int]:
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker

    from app.db.modelos import Ticket

    with sessionmaker(banco)() as sessao:
        return list(
            sessao.scalars(
                select(Ticket.id)
                .where(Ticket.telegram_chat_id == chat)
                .order_by(Ticket.id)
            )
        )
