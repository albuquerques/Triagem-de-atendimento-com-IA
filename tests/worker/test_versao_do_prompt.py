"""O worker roda o prompt 4 e grava essa versão junto da classificação.

A versão fica gravada em `classificacoes.versao_prompt` porque é ela que explica
por que a sugestão ficou daquele jeito: a mesma mensagem responde diferente no
prompt 3 e no 4. Sem o registro, uma sugestão antiga seria lida com a régua do
prompt de hoje.

Nada aqui chama a IA de verdade: o SDK responde pelo transporte falso, com uma
chave fictícia.
"""

import json

import httpx
from sqlalchemy import select

from app.config import Configuracao, ler_configuracao
from app.db.modelos import Classificacao
from app.ia.prompt import PROMPT_CLASSIFICACAO_V4, VERSAO_PROMPT
from app.iniciar_worker import criar_cliente_ia
from app.worker import processamento
from app.worker.fila import reservar_ticket

CHAVE_FICTICIA = "chave-ficticia-t29a"
CLASSIFICACAO = {
    "categoria": "financeiro",
    "prioridade": "alta",
    "assunto": "Cobrança duplicada",
    "resposta_sugerida": "A nossa equipe vai confirmar essa cobrança.",
    "artigos_usados": [],
}


def resposta_do_sdk(conteudo: dict) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "role": "model",
                        "parts": [{"text": json.dumps(conteudo)}],
                    },
                }
            ]
        },
    )


def test_o_sistema_esta_no_prompt_4():
    assert VERSAO_PROMPT == "4"


def test_worker_usa_o_prompt_4_e_grava_a_versao(
    sessoes, criar_ticket, transporte_falso, monkeypatch
):
    monkeypatch.setenv("IA_CLIENTE", "gemini")
    monkeypatch.setenv("IA_MODELO", "gemini-ficticio")
    monkeypatch.setenv("GEMINI_API_KEY", CHAVE_FICTICIA)
    requisicoes = transporte_falso(resposta_do_sdk(CLASSIFICACAO))
    # O worker monta o cliente sem dizer a versão: ela vem do padrão do sistema.
    cliente = criar_cliente_ia(ler_configuracao())

    ticket_id = criar_ticket()
    reserva = reservar_ticket(sessoes)
    processamento.processar_ticket(sessoes, cliente, Configuracao(), reserva)

    (requisicao,) = requisicoes
    corpo = json.loads(requisicao.content)
    assert corpo["systemInstruction"]["parts"][0]["text"] == PROMPT_CLASSIFICACAO_V4

    with sessoes() as sessao:
        classificacao = sessao.scalars(
            select(Classificacao).where(Classificacao.ticket_id == ticket_id)
        ).one()
        assert classificacao.versao_prompt == "4"
        assert classificacao.modelo == "gemini-ficticio"
        assert classificacao.resposta_sugerida == CLASSIFICACAO["resposta_sugerida"]
