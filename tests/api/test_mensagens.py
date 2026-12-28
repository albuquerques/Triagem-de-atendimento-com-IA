"""Canal do ticket e conversa: leitura, envio da resposta e reenvio.

A API só grava a resposta do atendente como pendente de envio. Quem fala com o
Telegram é outro processo, então nenhum teste daqui precisa de rede nem de token.
"""

from datetime import UTC, datetime
from itertools import count
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.api.esquemas import TEXTO_MAXIMO
from app.api.rotas import (
    CANAL_SEM_ENVIO,
    CHAT_COM_TICKET_ABERTO,
    CHAVE_DE_OUTRO_TICKET,
    MENSAGEM_AUSENTE,
    REENVIO_SO_DE_FALHA,
    TICKET_RESOLVIDO,
)
from app.db.modelos import Mensagem, Ticket
from app.formatos import AutorMensagem, CanalTicket, EstadoDeEnvio, StatusTicket

BASE = datetime(2026, 12, 1, 12, tzinfo=UTC)
CHAT = 9001
ENVIO = {"nome": "Ana Souza", "email": "ana@exemplo.com", "mensagem": "Minha fatura veio errada."}


@pytest.fixture
def criar_do_telegram(sessao):
    """Grava um ticket do Telegram e, se pedido, as falas da conversa.

    O id da mensagem no Telegram é sequencial dentro da suíte, porque o par de
    chat e id é único: dois tickets do mesmo chat não repetem o id de uma fala.
    """
    proximo_id = count(1)

    def gravar(
        *,
        chat: int = CHAT,
        resolvido: bool = False,
        status: StatusTicket = StatusTicket.PENDENTE,
        falas: tuple[AutorMensagem, ...] = (AutorMensagem.CLIENTE,),
    ) -> Ticket:
        ticket = Ticket(
            nome="Cliente do bot",
            mensagem="Não consigo abrir a aula de ontem.",
            canal=CanalTicket.TELEGRAM,
            telegram_chat_id=chat,
            status=status,
            criado_em=BASE,
            proxima_tentativa_em=BASE,
            resolvido_em=BASE if resolvido else None,
        )
        sessao.add(ticket)
        sessao.flush()

        for ordem, autor in enumerate(falas):
            do_cliente = autor is AutorMensagem.CLIENTE
            sessao.add(
                Mensagem(
                    ticket_id=ticket.id,
                    autor=autor,
                    texto=f"Fala {ordem}",
                    telegram_chat_id=chat,
                    telegram_message_id=next(proximo_id) if do_cliente else None,
                    chave_envio=None if do_cliente else uuid4(),
                    envio_estado=None if do_cliente else EstadoDeEnvio.ENVIADO,
                )
            )
        sessao.flush()
        return ticket

    return gravar


def _mensagens(sessao, ticket_id: int) -> list[Mensagem]:
    return list(
        sessao.scalars(
            select(Mensagem).where(Mensagem.ticket_id == ticket_id).order_by(Mensagem.id)
        )
    )


def test_o_ticket_do_formulario_comeca_a_conversa_com_a_mensagem_do_cliente(
    app_da_api, enviar, pedir, sessao
):
    criado = enviar(app_da_api, "/api/tickets", json=ENVIO)
    assert criado.status_code == 201

    detalhe = pedir(app_da_api, f"/api/tickets/{criado.json()['id']}").json()

    assert detalhe["canal"] == "formulario"
    assert [(fala["autor"], fala["texto"], fala["envio"]) for fala in detalhe["conversa"]] == [
        ("cliente", ENVIO["mensagem"], None)
    ]
    # A conversa começa junto do ticket, para a ordem ser a do que aconteceu.
    assert detalhe["conversa"][0]["criado_em"] == detalhe["criado_em"]


def test_o_detalhe_do_telegram_traz_o_canal_a_conversa_e_o_estado_do_envio(
    app_da_api, pedir, criar_do_telegram
):
    ticket = criar_do_telegram(falas=(AutorMensagem.CLIENTE, AutorMensagem.ATENDENTE))

    detalhe = pedir(app_da_api, f"/api/tickets/{ticket.id}").json()

    assert detalhe["canal"] == "telegram"
    assert detalhe["email"] is None
    assert [fala["autor"] for fala in detalhe["conversa"]] == ["cliente", "atendente"]
    assert detalhe["conversa"][0]["envio"] is None
    assert detalhe["conversa"][1]["envio"] == {
        "estado": "enviado",
        "tentativas": 0,
        "erro": None,
    }


@pytest.mark.parametrize(
    ("falas", "aguardando"),
    [
        ((AutorMensagem.CLIENTE,), True),
        ((AutorMensagem.CLIENTE, AutorMensagem.ATENDENTE), False),
        ((AutorMensagem.CLIENTE, AutorMensagem.ATENDENTE, AutorMensagem.CLIENTE), True),
        # O aviso automático do processo do Telegram não é resposta de ninguém.
        ((AutorMensagem.CLIENTE, AutorMensagem.SISTEMA), True),
        (
            (AutorMensagem.CLIENTE, AutorMensagem.ATENDENTE, AutorMensagem.SISTEMA),
            False,
        ),
        ((AutorMensagem.SISTEMA,), False),
    ],
)
def test_a_lista_diz_quando_o_cliente_do_telegram_aguarda_resposta(
    app_da_api, pedir, criar_do_telegram, falas, aguardando
):
    criar_do_telegram(falas=falas)

    linha = pedir(app_da_api, "/api/tickets").json()[0]

    assert linha["canal"] == "telegram"
    assert linha["aguardando_resposta"] is aguardando


def test_o_ticket_resolvido_nao_aguarda_resposta(app_da_api, pedir, criar_do_telegram):
    """Resolvido é atendimento encerrado: não há espera para o painel apontar."""
    criar_do_telegram(
        status=StatusTicket.CLASSIFICADO, resolvido=True, falas=(AutorMensagem.CLIENTE,)
    )

    linha = pedir(app_da_api, "/api/tickets?resolucao=resolvidos").json()[0]

    assert linha["aguardando_resposta"] is False


def test_o_ticket_do_formulario_nunca_consta_como_aguardando_resposta(
    app_da_api, enviar, pedir
):
    """A resposta do formulário sai por e-mail, fora do sistema."""
    enviar(app_da_api, "/api/tickets", json=ENVIO)

    linha = pedir(app_da_api, "/api/tickets").json()[0]

    assert linha["canal"] == "formulario"
    assert linha["aguardando_resposta"] is False


def test_a_resposta_fica_pendente_de_envio_e_a_api_nao_entrega_nada(
    app_da_api, enviar, criar_do_telegram, sessao
):
    ticket = criar_do_telegram()

    resposta = enviar(
        app_da_api,
        f"/api/tickets/{ticket.id}/mensagens",
        json={"texto": "Já estamos verificando.", "chave": str(uuid4())},
    )

    assert resposta.status_code == 201
    assert resposta.json()["autor"] == "atendente"
    assert resposta.json()["envio"] == {"estado": "pendente", "tentativas": 0, "erro": None}

    gravada = _mensagens(sessao, ticket.id)[-1]
    assert gravada.envio_estado is EstadoDeEnvio.PENDENTE
    assert gravada.telegram_chat_id == CHAT
    # Sem id de mensagem no Telegram: ele só existe depois de uma entrega.
    assert gravada.telegram_message_id is None


def test_repetir_a_chave_devolve_a_mesma_mensagem_sem_gravar_outra(
    app_da_api, enviar, criar_do_telegram, sessao
):
    ticket = criar_do_telegram()
    envio = {"texto": "Já estamos verificando.", "chave": str(uuid4())}

    primeira = enviar(app_da_api, f"/api/tickets/{ticket.id}/mensagens", json=envio)
    segunda = enviar(app_da_api, f"/api/tickets/{ticket.id}/mensagens", json=envio)

    assert primeira.status_code == 201
    assert segunda.status_code == 200
    assert segunda.json() == primeira.json()
    assert sessao.scalar(
        select(func.count())
        .select_from(Mensagem)
        .where(Mensagem.ticket_id == ticket.id, Mensagem.autor == AutorMensagem.ATENDENTE)
    ) == 1


def test_repetir_a_chave_devolve_a_mensagem_mesmo_com_o_ticket_resolvido(
    app_da_api, enviar, requisitar, criar_do_telegram
):
    """O reenvio da tela depois de uma queda de rede não pode virar erro."""
    ticket = criar_do_telegram(status=StatusTicket.CLASSIFICADO)
    envio = {"texto": "Já estamos verificando.", "chave": str(uuid4())}
    primeira = enviar(app_da_api, f"/api/tickets/{ticket.id}/mensagens", json=envio)
    requisitar(app_da_api, "POST", f"/api/tickets/{ticket.id}/resolucao")

    segunda = enviar(app_da_api, f"/api/tickets/{ticket.id}/mensagens", json=envio)

    assert segunda.status_code == 200
    assert segunda.json() == primeira.json()


def test_a_chave_usada_em_outro_ticket_e_recusada(
    app_da_api, enviar, criar_do_telegram
):
    primeiro = criar_do_telegram(chat=CHAT)
    segundo = criar_do_telegram(chat=CHAT + 1)
    envio = {"texto": "Já estamos verificando.", "chave": str(uuid4())}
    enviar(app_da_api, f"/api/tickets/{primeiro.id}/mensagens", json=envio)

    resposta = enviar(app_da_api, f"/api/tickets/{segundo.id}/mensagens", json=envio)

    assert resposta.status_code == 409
    assert resposta.json()["detail"] == CHAVE_DE_OUTRO_TICKET


def test_o_ticket_do_formulario_nao_recebe_resposta_pelo_sistema(
    app_da_api, enviar, sessao
):
    criado = enviar(app_da_api, "/api/tickets", json=ENVIO).json()

    resposta = enviar(
        app_da_api,
        f"/api/tickets/{criado['id']}/mensagens",
        json={"texto": "Já estamos verificando.", "chave": str(uuid4())},
    )

    assert resposta.status_code == 409
    assert resposta.json()["detail"] == CANAL_SEM_ENVIO
    assert len(_mensagens(sessao, criado["id"])) == 1


def test_o_ticket_resolvido_nao_recebe_resposta(app_da_api, enviar, criar_do_telegram):
    ticket = criar_do_telegram(status=StatusTicket.CLASSIFICADO, resolvido=True)

    resposta = enviar(
        app_da_api,
        f"/api/tickets/{ticket.id}/mensagens",
        json={"texto": "Já estamos verificando.", "chave": str(uuid4())},
    )

    assert resposta.status_code == 409
    assert resposta.json()["detail"] == TICKET_RESOLVIDO


def test_o_envio_em_ticket_inexistente_devolve_404(app_da_api, enviar):
    resposta = enviar(
        app_da_api,
        "/api/tickets/9999/mensagens",
        json={"texto": "Olá", "chave": str(uuid4())},
    )

    assert resposta.status_code == 404


@pytest.mark.parametrize(
    ("corpo", "campo", "mensagem"),
    [
        ({"texto": "   ", "chave": "00000000-0000-4000-8000-000000000001"}, "texto", "Escreva a mensagem."),
        (
            {"texto": "a" * (TEXTO_MAXIMO + 1), "chave": "00000000-0000-4000-8000-000000000001"},
            "texto",
            f"Use no máximo {TEXTO_MAXIMO} caracteres.",
        ),
        ({"texto": "Olá", "chave": "nao-e-uuid"}, "chave", "Informe a chave do envio como UUID."),
        ({"texto": "Olá"}, "chave", "Informe a chave do envio."),
    ],
)
def test_o_envio_invalido_aponta_o_campo(
    app_da_api, enviar, criar_do_telegram, corpo, campo, mensagem
):
    ticket = criar_do_telegram()

    resposta = enviar(app_da_api, f"/api/tickets/{ticket.id}/mensagens", json=corpo)

    assert resposta.status_code == 422
    assert resposta.json()["erros"] == [{"campo": campo, "mensagem": mensagem}]


@pytest.fixture
def com_falha(sessao, criar_do_telegram):
    """Um ticket do Telegram com uma resposta cuja entrega falhou."""

    def gravar() -> tuple[Ticket, Mensagem]:
        ticket = criar_do_telegram()
        mensagem = Mensagem(
            ticket_id=ticket.id,
            autor=AutorMensagem.ATENDENTE,
            texto="Já estamos verificando.",
            telegram_chat_id=CHAT,
            chave_envio=uuid4(),
            envio_estado=EstadoDeEnvio.FALHOU,
            envio_tentativas=3,
            envio_erro="pode ter sido entregue",
        )
        sessao.add(mensagem)
        sessao.flush()
        return ticket, mensagem

    return gravar


def test_o_reenvio_devolve_a_mensagem_a_fila_com_as_tentativas_zeradas(
    app_da_api, enviar, com_falha, sessao
):
    ticket, mensagem = com_falha()

    resposta = enviar(
        app_da_api, f"/api/tickets/{ticket.id}/mensagens/{mensagem.id}/reenvio"
    )

    assert resposta.status_code == 200
    assert resposta.json()["envio"] == {"estado": "pendente", "tentativas": 0, "erro": None}
    sessao.refresh(mensagem)
    assert mensagem.envio_proxima_tentativa_em is not None


@pytest.mark.parametrize("estado", [EstadoDeEnvio.PENDENTE, EstadoDeEnvio.ENVIADO])
def test_so_uma_mensagem_que_falhou_pode_ser_reenviada(
    app_da_api, enviar, com_falha, sessao, estado
):
    ticket, mensagem = com_falha()
    mensagem.envio_estado = estado
    sessao.flush()

    resposta = enviar(
        app_da_api, f"/api/tickets/{ticket.id}/mensagens/{mensagem.id}/reenvio"
    )

    assert resposta.status_code == 409
    assert resposta.json()["detail"] == REENVIO_SO_DE_FALHA


def test_o_reenvio_de_mensagem_de_outro_ticket_devolve_404(
    app_da_api, enviar, com_falha, criar_do_telegram
):
    _, mensagem = com_falha()
    outro = criar_do_telegram(chat=CHAT + 1)

    resposta = enviar(
        app_da_api, f"/api/tickets/{outro.id}/mensagens/{mensagem.id}/reenvio"
    )

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == MENSAGEM_AUSENTE


def test_reabrir_recusa_quando_o_chat_ja_tem_outro_ticket_aberto(
    app_da_api, requisitar, criar_do_telegram
):
    resolvido = criar_do_telegram(status=StatusTicket.CLASSIFICADO, resolvido=True)
    aberto = criar_do_telegram()

    resposta = requisitar(
        app_da_api, "DELETE", f"/api/tickets/{resolvido.id}/resolucao"
    )

    assert resposta.status_code == 409
    assert resposta.json()["detail"] == CHAT_COM_TICKET_ABERTO.format(outro=aberto.id)


def test_reabrir_funciona_quando_o_chat_nao_tem_outro_ticket_aberto(
    app_da_api, requisitar, criar_do_telegram
):
    resolvido = criar_do_telegram(status=StatusTicket.CLASSIFICADO, resolvido=True)

    resposta = requisitar(
        app_da_api, "DELETE", f"/api/tickets/{resolvido.id}/resolucao"
    )

    assert resposta.status_code == 200
    assert resposta.json()["resolvido_em"] is None
