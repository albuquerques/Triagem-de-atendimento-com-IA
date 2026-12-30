"""Falhas da IA: criação com ela fora do ar e os caminhos até a revisão manual."""

from http import HTTPStatus

from app.formatos import StatusTicket


def test_ticket_e_criado_com_a_ia_indisponivel(
    criar_ticket, cliente_do_painel, worker, registros, esperar
):
    """A IA fora do ar não impede o envio: o ticket fica salvo e pendente."""
    # O worker sobe antes do envio e já está consultando a fila com a IA fora.
    worker("indisponivel")
    resposta = criar_ticket()

    assert resposta.status_code == HTTPStatus.CREATED
    ticket_id = resposta.json()["id"]
    assert resposta.json()["status"] == StatusTicket.PENDENTE

    esperar(
        lambda: registros.resultados(ticket_id) == ["api_indisponivel"],
        mensagem="O worker não registrou a tentativa com a API fora do ar",
    )
    # Uma tentativa gasta de três: o ticket continua na fila, sem classificação.
    assert registros.status(ticket_id) == StatusTicket.PENDENTE
    assert registros.tentativas(ticket_id) == 1
    assert registros.classificacoes(ticket_id) == []
    assert cliente_do_painel.get(f"/api/tickets/{ticket_id}").json()["classificacao"] is None


def test_revisao_manual_apos_dois_json_invalidos(
    ticket_pendente, worker, esperar_status, registros
):
    """Duas respostas fora do formato na mesma reserva encerram a triagem automática."""
    worker("invalida", "invalida")

    esperar_status(ticket_pendente, StatusTicket.REVISAO_MANUAL)
    assert registros.resultados(ticket_pendente) == ["resposta_invalida"] * 2
    # As duas chamadas saíram da mesma reserva, sem gastar outra tentativa.
    assert registros.tentativas(ticket_pendente) == 1
    assert registros.classificacoes(ticket_pendente) == []


def test_revisao_manual_apos_falha_da_api_na_terceira_tentativa(
    ticket_pendente, worker, esperar_status, registros
):
    """Com duas tentativas gastas, a falha da API na terceira vai para revisão."""
    registros.vencer_reserva(ticket_pendente, tentativas=2)

    worker("indisponivel")

    esperar_status(ticket_pendente, StatusTicket.REVISAO_MANUAL)
    assert registros.tentativas(ticket_pendente) == 3
    assert registros.resultados(ticket_pendente) == ["api_indisponivel"]
    assert registros.classificacoes(ticket_pendente) == []


def test_terceira_reserva_vencida_vai_para_revisao_manual(
    ticket_pendente, worker, esperar_status, registros
):
    """A terceira reserva vencida encerra a triagem sem uma quarta reserva."""
    registros.vencer_reserva(ticket_pendente, tentativas=3)

    worker("sucesso")

    esperar_status(ticket_pendente, StatusTicket.REVISAO_MANUAL)
    # Mesmo com o roteiro de sucesso, não houve nova reserva nem chamada à IA.
    assert registros.tentativas(ticket_pendente) == 3
    assert registros.resultados(ticket_pendente) == []
    assert registros.classificacoes(ticket_pendente) == []
