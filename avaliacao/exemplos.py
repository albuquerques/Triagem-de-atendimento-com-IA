"""Leitura do conjunto rotulado de `mensagens.csv`.

`categoria` e `prioridade` chegaram vazias no primeiro PR da T12 e foram
preenchidas com os rótulos que Ricardo revisou. A conferência continua: enquanto
faltar um rótulo, a avaliação não pode começar, porque comparar modelos sem
gabarito só gastaria cota gratuita sem produzir taxa de acerto nenhuma. Por isso
a leitura recusa o conjunto incompleto e diz exatamente quais linhas faltam.
"""

import csv
from dataclasses import dataclass
from pathlib import Path

from app.formatos import Categoria, Prioridade

CAMINHO_PADRAO = Path(__file__).resolve().parent / "mensagens.csv"
CABECALHO = ("id", "mensagem", "categoria", "prioridade")
TOTAL_ESPERADO = 50


@dataclass(frozen=True)
class Exemplo:
    """Uma mensagem fictícia com o rótulo que Ricardo revisou."""

    id: str
    mensagem: str
    categoria: Categoria
    prioridade: Prioridade


class ProblemaNoConjunto(Exception):
    """O conjunto não serve para avaliar; nenhuma chamada deve acontecer."""


class EstruturaInvalida(ProblemaNoConjunto):
    """Cabeçalho, identificadores ou mensagens fora do formato combinado."""


class RotulosIncompletos(ProblemaNoConjunto):
    """Faltam rótulos, ou algum rótulo não é um valor conhecido.

    `faltando` traz os ids sem categoria ou sem prioridade e `invalidos`, os ids
    cujo rótulo foi preenchido com um valor que o projeto não usa. Os dois
    impedem a avaliação, e a mensagem lista os ids para o preenchimento ser
    direto.
    """

    def __init__(self, faltando: list[str], invalidos: list[str]) -> None:
        self.faltando = faltando
        self.invalidos = invalidos
        super().__init__(_descrever_pendencias(faltando, invalidos))


def _lista(ids: list[str]) -> str:
    return ", ".join(ids)


def _descrever_pendencias(faltando: list[str], invalidos: list[str]) -> str:
    partes = []
    if faltando:
        partes.append(
            f"{len(faltando)} linha(s) sem categoria ou prioridade: {_lista(faltando)}"
        )
    if invalidos:
        partes.append(
            f"{len(invalidos)} linha(s) com rótulo desconhecido: {_lista(invalidos)}"
        )
    return "; ".join(partes)


def _conferir_estrutura(campos: list[str] | None, linhas: list[dict[str, str]]) -> None:
    if campos is None or tuple(campos) != CABECALHO:
        esperado = ",".join(CABECALHO)
        raise EstruturaInvalida(f"O cabeçalho precisa ser exatamente `{esperado}`.")

    if len(linhas) != TOTAL_ESPERADO:
        raise EstruturaInvalida(
            f"O conjunto precisa ter {TOTAL_ESPERADO} mensagens; há {len(linhas)}."
        )

    vistos: set[str] = set()
    repetidos: list[str] = []
    sem_id: list[int] = []
    sem_mensagem: list[str] = []
    desalinhadas: list[int] = []

    for posicao, linha in enumerate(linhas, start=2):
        # O DictReader junta as colunas sobrando sob a chave nula e deixa como
        # nulo o valor das colunas que faltaram.
        if None in linha or any(linha.get(campo) is None for campo in CABECALHO):
            desalinhadas.append(posicao)
            continue

        identificador = (linha["id"] or "").strip()
        if not identificador:
            sem_id.append(posicao)
            continue
        if identificador in vistos:
            repetidos.append(identificador)
        vistos.add(identificador)
        if not (linha["mensagem"] or "").strip():
            sem_mensagem.append(identificador)

    if desalinhadas:
        posicoes = ", ".join(str(posicao) for posicao in desalinhadas)
        raise EstruturaInvalida(
            "Linha(s) com número de colunas diferente do cabeçalho, pela ordem do "
            f"arquivo: {posicoes}. Confira as vírgulas e as aspas."
        )
    if sem_id:
        posicoes = ", ".join(str(posicao) for posicao in sem_id)
        raise EstruturaInvalida(f"Linha(s) sem id, pela ordem do arquivo: {posicoes}.")
    if repetidos:
        raise EstruturaInvalida(f"Id(s) repetido(s): {_lista(sorted(set(repetidos)))}.")
    if sem_mensagem:
        raise EstruturaInvalida(f"Mensagem vazia em: {_lista(sem_mensagem)}.")


def carregar_exemplos(caminho: Path | str = CAMINHO_PADRAO) -> list[Exemplo]:
    """Lê o conjunto rotulado, ou recusa dizendo o que falta preencher.

    A conferência acontece inteira antes de qualquer chamada a modelo: um
    conjunto incompleto para o script aqui, sem gastar uma única chamada.
    """
    arquivo = Path(caminho)
    with arquivo.open(encoding="utf-8", newline="") as aberto:
        leitor = csv.DictReader(aberto)
        linhas = list(leitor)
        _conferir_estrutura(leitor.fieldnames, linhas)

    exemplos: list[Exemplo] = []
    faltando: list[str] = []
    invalidos: list[str] = []

    for linha in linhas:
        identificador = linha["id"].strip()
        categoria_bruta = (linha["categoria"] or "").strip()
        prioridade_bruta = (linha["prioridade"] or "").strip()

        if not categoria_bruta or not prioridade_bruta:
            faltando.append(identificador)
            continue

        try:
            categoria = Categoria(categoria_bruta)
            prioridade = Prioridade(prioridade_bruta)
        except ValueError:
            invalidos.append(identificador)
            continue

        exemplos.append(
            Exemplo(
                id=identificador,
                mensagem=linha["mensagem"].strip(),
                categoria=categoria,
                prioridade=prioridade,
            )
        )

    if faltando or invalidos:
        raise RotulosIncompletos(faltando, invalidos)

    return exemplos
