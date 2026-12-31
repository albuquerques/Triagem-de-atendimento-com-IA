"""Caminho completo: o formulário envia, o worker classifica e o painel acompanha."""

from http import HTTPStatus

from app.formatos import OrigemClassificacao, StatusTicket
from app.ia.falso import RESPOSTA_PADRAO

MENSAGEM = "Minha assinatura foi cobrada duas vezes neste mês."


def _linha_do_painel(cliente_do_painel, ticket_id: int, **filtros) -> dict:
    resposta = cliente_do_painel.get("/api/tickets", params=filtros)
    assert resposta.status_code == HTTPStatus.OK
    linhas = [linha for linha in resposta.json() if linha["id"] == ticket_id]
    assert len(linhas) == 1
    return linhas[0]


def test_ticket_enviado_e_salvo_classificado_e_acompanhado(
    criar_ticket, cliente_do_painel, worker, esperar_status, registros
):
    """O ticket é salvo antes da IA, classificado pelo worker e visto no painel."""
    resposta = criar_ticket(MENSAGEM)

    # A API confirma o envio sem nenhum worker no ar, ou seja, sem chamar a IA.
    assert resposta.status_code == HTTPStatus.CREATED
    criado = resposta.json()
    assert criado["status"] == StatusTicket.PENDENTE

    ticket_id = criado["id"]
    antes = _linha_do_painel(cliente_do_painel, ticket_id)
    assert antes["status"] == StatusTicket.PENDENTE
    assert antes["categoria"] is None
    assert antes["assunto"] is None
    assert antes["resumo"] == MENSAGEM

    worker("sucesso")
    detalhe = esperar_status(ticket_id, StatusTicket.CLASSIFICADO)

    assert detalhe["mensagem"] == MENSAGEM
    classificacao = detalhe["classificacao"]
    assert classificacao["origem"] == OrigemClassificacao.IA
    assert classificacao["categoria"] == RESPOSTA_PADRAO.categoria
    assert classificacao["prioridade"] == RESPOSTA_PADRAO.prioridade
    assert classificacao["assunto"] == RESPOSTA_PADRAO.assunto
    assert classificacao["resposta_sugerida"] == RESPOSTA_PADRAO.resposta_sugerida

    depois = _linha_do_painel(cliente_do_painel, ticket_id, status=StatusTicket.CLASSIFICADO)
    assert depois["assunto"] == RESPOSTA_PADRAO.assunto
    assert depois["categoria"] == RESPOSTA_PADRAO.categoria
    assert depois["prioridade"] == RESPOSTA_PADRAO.prioridade

    contagens = cliente_do_painel.get("/api/contagens").json()
    assert contagens == {"abertos": 1, "revisao_manual": 0, "resolvidos": 0}

    # Uma reserva e uma chamada bastaram para classificar.
    assert registros.tentativas(ticket_id) == 1
    assert registros.resultados(ticket_id) == ["sucesso"]
