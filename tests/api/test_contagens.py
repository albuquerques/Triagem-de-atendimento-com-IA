"""Contagens do menu: uma consulta só, com revisão manual contando só abertos."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import event

from app.db.modelos import Ticket
from app.formatos import StatusTicket

BASE = datetime(2026, 12, 1, 12, tzinfo=UTC)


@pytest.fixture
def criar(sessao):
    def gravar(
        status: StatusTicket = StatusTicket.PENDENTE, *, resolvido: bool = False
    ) -> Ticket:
        ticket = Ticket(
            nome="Ana Souza",
            email="ana@exemplo.com",
            mensagem="Minha fatura veio com valor errado.",
            status=status,
            criado_em=BASE,
            proxima_tentativa_em=BASE,
            resolvido_em=BASE if resolvido else None,
        )
        sessao.add(ticket)
        sessao.flush()
        return ticket

    return gravar


def contar(app_da_api, pedir) -> dict:
    resposta = pedir(app_da_api, "/api/contagens")
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_sem_tickets_tudo_zero(app_da_api, pedir):
    assert contar(app_da_api, pedir) == {
        "abertos": 0,
        "revisao_manual": 0,
        "resolvidos": 0,
    }


def test_conta_cada_visao(app_da_api, pedir, criar):
    criar(StatusTicket.PENDENTE)
    criar(StatusTicket.CLASSIFICADO)
    criar(StatusTicket.REVISAO_MANUAL)
    criar(StatusTicket.CLASSIFICADO, resolvido=True)

    assert contar(app_da_api, pedir) == {
        "abertos": 3,
        "revisao_manual": 1,
        "resolvidos": 1,
    }


def test_resolvido_nao_entra_em_revisao_manual(app_da_api, pedir, criar, sessao):
    """A visão Revisão manual recorta só os abertos.

    Um ticket resolvido é sempre `classificado`, porque a restrição do banco não
    admite outra coisa; ao reabrir, o status de triagem pode voltar a revisão
    manual e o ticket muda de visão.
    """
    ticket = criar(StatusTicket.CLASSIFICADO, resolvido=True)
    assert contar(app_da_api, pedir) == {
        "abertos": 0,
        "revisao_manual": 0,
        "resolvidos": 1,
    }

    ticket.resolvido_em = None
    ticket.status = StatusTicket.REVISAO_MANUAL
    sessao.flush()

    assert contar(app_da_api, pedir) == {
        "abertos": 1,
        "revisao_manual": 1,
        "resolvidos": 0,
    }


def test_aberto_e_o_ticket_sem_data_de_resolucao(app_da_api, pedir, criar):
    """Mesma definição da listagem: aberto é `resolvido_em` nulo."""
    criar(StatusTicket.CLASSIFICADO)

    assert contar(app_da_api, pedir)["abertos"] == 1


def test_as_tres_contagens_saem_da_mesma_consulta(app_da_api, pedir, criar, sessao):
    """Três comandos poderiam cair em instantes diferentes no `READ COMMITTED`.

    Entre um e outro, o worker classifica ou a tela resolve um ticket, e o menu
    somaria um ticket duas vezes, ou nenhuma. Uma varredura só não tem essa
    brecha, então o teste fixa que a leitura é uma.
    """
    criar(StatusTicket.PENDENTE)
    comandos: list[str] = []
    conexao = sessao.get_bind()

    @event.listens_for(conexao, "before_cursor_execute")
    def anotar(conexao, cursor, instrucao, parametros, contexto, muitos):
        if "FROM tickets" in instrucao:
            comandos.append(instrucao)

    try:
        contar(app_da_api, pedir)
    finally:
        event.remove(conexao, "before_cursor_execute", anotar)

    assert len(comandos) == 1, comandos
