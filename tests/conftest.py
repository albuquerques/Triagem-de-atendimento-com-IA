"""Peças compartilhadas pelos testes que falam com o SDK do Gemini.

O transporte falso vive aqui, e não dentro de um arquivo de teste, porque dois
conjuntos precisam dele: os testes do cliente, em `tests/ia`, e os do worker,
que exercitam o cliente real contra o banco. Nenhum deles toca a rede ou usa
chave de verdade.
"""

import httpx
import pytest
from google import genai


@pytest.fixture
def transporte_falso(monkeypatch):
    cliente_sdk = genai.Client
    requisicoes = []

    def configurar(*respostas):
        fila = iter(respostas)

        async def responder(requisicao):
            requisicoes.append(requisicao)
            resposta = next(fila)
            if isinstance(resposta, Exception):
                raise resposta
            if callable(resposta):
                return await resposta()
            return resposta

        def com_transporte_falso(*, http_options, **kwargs):
            http_options.async_client_args["transport"] = httpx.MockTransport(responder)
            return cliente_sdk(http_options=http_options, **kwargs)

        monkeypatch.setattr(genai, "Client", com_transporte_falso)
        return requisicoes

    return configurar
