"""Apoio dos testes da avaliação: conjuntos rotulados e clientes de mentira."""

import csv
from itertools import cycle
from pathlib import Path

import pytest

from app.formatos import Categoria, Prioridade
from app.ia.contrato import ClassificacaoIA
from app.ia.falso import ClienteIAFalso
from avaliacao.exemplos import CABECALHO, TOTAL_ESPERADO, Exemplo
from avaliacao.resultados import Registro


def _classificacao(
    categoria: Categoria, prioridade: Prioridade, modelo: str = "falso"
) -> ClassificacaoIA:
    """Resposta válida para alimentar o cliente falso."""
    return ClassificacaoIA(
        categoria=categoria,
        prioridade=prioridade,
        assunto="Assunto fictício",
        resposta_sugerida="Resposta fictícia.",
        modelo=modelo,
        versao_prompt="teste",
    )


@pytest.fixture
def classificacao():
    return _classificacao


@pytest.fixture
def escrever_csv(tmp_path: Path):
    """Grava um CSV no formato do conjunto e devolve o caminho."""

    def gravar(linhas: list[dict[str, str]], cabecalho=CABECALHO) -> Path:
        destino = tmp_path / "mensagens.csv"
        with destino.open("w", encoding="utf-8", newline="") as aberto:
            escritor = csv.DictWriter(aberto, fieldnames=list(cabecalho))
            escritor.writeheader()
            escritor.writerows(linhas)
        return destino

    return gravar


def _linha(
    numero: int, categoria: str = "financeiro", prioridade: str = "alta"
) -> dict[str, str]:
    return {
        "id": f"M{numero:03d}",
        "mensagem": f"Mensagem fictícia {numero}.",
        "categoria": categoria,
        "prioridade": prioridade,
    }


@pytest.fixture
def linha():
    """Uma linha do CSV, para o teste mexer só no campo que lhe interessa."""
    return _linha


@pytest.fixture
def conjunto_completo(escrever_csv):
    """Os 50 exemplos exigidos, rotulados em rodízio pelos valores conhecidos."""
    categorias = cycle([valor.value for valor in Categoria])
    prioridades = cycle([valor.value for valor in Prioridade])

    return escrever_csv(
        [
            _linha(numero, next(categorias), next(prioridades))
            for numero in range(1, TOTAL_ESPERADO + 1)
        ]
    )


@pytest.fixture
def exemplos() -> list[Exemplo]:
    """Três exemplos, um por prioridade, com categorias diferentes."""
    return [
        Exemplo("M001", "Cobrança em dobro.", Categoria.FINANCEIRO, Prioridade.ALTA),
        Exemplo("M002", "Esqueci a senha.", Categoria.ACESSO_CONTA, Prioridade.MEDIA),
        Exemplo("M003", "Vocês têm curso novo?", Categoria.OUTROS, Prioridade.BAIXA),
    ]


@pytest.fixture
def registro(tmp_path: Path) -> Registro:
    return Registro(tmp_path / "resultados.jsonl")


@pytest.fixture
def cliente_com_tokens():
    """Classe de cliente que publica tokens, como o Gemini faz."""
    return ClienteComTokens


class ClienteComTokens:
    """Cliente falso que também publica o uso de tokens.

    O `ClienteIAFalso` não tem `ultimo_uso_tokens`, porque não chama ninguém. O
    Gemini tem, e a execução lê o atributo quando ele existe; este cliente cobre
    esse caminho sem depender do SDK nem de rede.
    """

    def __init__(self, respostas, tokens=(10, 4, 14)) -> None:
        self._falso = ClienteIAFalso(respostas)
        self._tokens = tokens
        self.ultimo_uso_tokens = None

    def classificar(self, mensagem: str, *, timeout_segundos: float, artigos=()):
        entrada, saida, total = self._tokens
        self.ultimo_uso_tokens = _Uso(entrada, saida, total)
        return self._falso.classificar(
            mensagem, timeout_segundos=timeout_segundos, artigos=artigos
        )


class _Uso:
    def __init__(self, entrada: int, saida: int, total: int) -> None:
        self.entrada = entrada
        self.saida = saida
        self.total = total
