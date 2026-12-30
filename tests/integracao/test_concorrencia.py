"""Dois processos disputando a fila: reserva única, queda e correção manual."""

from http import HTTPStatus

from app.formatos import Categoria, OrigemClassificacao, Prioridade, StatusTicket

CORRECAO = {
    "categoria": Categoria.FINANCEIRO.value,
    "prioridade": Prioridade.ALTA.value,
    "assunto": "Cobrança em duplicidade",
    "resposta_sugerida": "Vamos estornar a cobrança extra ainda hoje.",
}


def test_apenas_um_worker_processa_o_ticket(
    ticket_pendente, worker, esperar_status, registros
):
    """Com dois workers no ar, só um reserva e classifica o ticket."""
    primeiro = worker("sucesso")
    segundo = worker("sucesso")

    esperar_status(ticket_pendente, StatusTicket.CLASSIFICADO)
    assert primeiro.esta_ativo() and segundo.esta_ativo()
    assert registros.tentativas(ticket_pendente) == 1
    assert registros.resultados(ticket_pendente) == ["sucesso"]
    assert registros.classificacoes(ticket_pendente) == [OrigemClassificacao.IA]


def test_recuperacao_apos_queda_do_worker(
    ticket_pendente, worker, esperar, esperar_status, registros
):
    """Derrubado no meio da classificação, o ticket volta à fila e outro o conclui."""
    travado = worker("travar")
    esperar(
        lambda: travado.chamadas_iniciadas() == 1,
        mensagem="O worker não chegou a chamar a IA",
    )
    travado.matar()

    # A queda não gravou nada: a reserva segue de pé até vencer.
    assert registros.status(ticket_pendente) == StatusTicket.PENDENTE
    assert registros.tentativas(ticket_pendente) == 1
    assert registros.resultados(ticket_pendente) == []
    assert registros.classificacoes(ticket_pendente) == []

    registros.vencer_reserva(ticket_pendente)
    worker("sucesso")

    detalhe = esperar_status(ticket_pendente, StatusTicket.CLASSIFICADO)
    assert detalhe["classificacao"]["origem"] == OrigemClassificacao.IA
    assert registros.tentativas(ticket_pendente) == 2
    assert registros.resultados(ticket_pendente) == ["sucesso"]


def test_correcao_manual_e_preservada(
    ticket_pendente, cliente_do_painel, worker, esperar, registros
):
    """A classificação da IA não sobrescreve a correção gravada durante a chamada."""
    em_chamada = worker("esperar")
    esperar(
        lambda: em_chamada.chamadas_iniciadas() == 1,
        mensagem="O worker não chegou a chamar a IA",
    )

    resposta = cliente_do_painel.post(
        f"/api/tickets/{ticket_pendente}/classificacao", json=CORRECAO
    )
    assert resposta.status_code == HTTPStatus.CREATED

    # Liberada a chamada, o encerramento limpo só retorna depois de o worker
    # concluir a reserva, então a espera não depende de pausa nenhuma.
    em_chamada.liberar()
    assert em_chamada.encerrar() == 0
    assert registros.resultados(ticket_pendente) == ["sucesso"]

    detalhe = cliente_do_painel.get(f"/api/tickets/{ticket_pendente}").json()
    assert detalhe["status"] == StatusTicket.CLASSIFICADO
    assert detalhe["classificacao"]["origem"] == OrigemClassificacao.MANUAL
    assert detalhe["classificacao"]["categoria"] == CORRECAO["categoria"]
    assert detalhe["classificacao"]["assunto"] == CORRECAO["assunto"]
    assert registros.classificacoes(ticket_pendente) == [OrigemClassificacao.MANUAL]
