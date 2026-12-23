"""Linha de comando da avaliação.

    python -m avaliacao                 # roda a cota de hoje e mostra o comparativo
    python -m avaliacao --so-relatorio  # só relê o que já está gravado
    python -m avaliacao --cliente falso # ensaio completo, sem rede e sem chave

O conjunto é conferido antes de tudo: enquanto faltar rótulo, o comando recusa,
lista os ids e termina sem fazer nenhuma chamada.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from avaliacao.execucao import TIMEOUT_PADRAO_SEGUNDOS, executar
from avaliacao.exemplos import (
    CAMINHO_PADRAO,
    ProblemaNoConjunto,
    RotulosIncompletos,
    carregar_exemplos,
)
from avaliacao.metricas import calcular
from avaliacao.modelos import MODELOS, POR_IDENTIFICADOR, ModeloAvaliado, criar_cliente
from avaliacao.relatorio import montar_relatorio, montar_resumo_da_execucao
from avaliacao.resultados import CAMINHO_PADRAO as REGISTRO_PADRAO
from avaliacao.resultados import Registro, RegistroCorrompido

RECUSA = 2
REGISTRO_ENSAIO = REGISTRO_PADRAO.with_name("resultados-ensaio.jsonl")


def _argumentos(argv: Sequence[str] | None) -> argparse.Namespace:
    analisador = argparse.ArgumentParser(
        prog="python -m avaliacao",
        description="Compara os modelos de classificação nas mensagens fictícias.",
    )
    analisador.add_argument(
        "--mensagens",
        type=Path,
        default=CAMINHO_PADRAO,
        help="CSV rotulado (padrão: avaliacao/mensagens.csv).",
    )
    analisador.add_argument(
        "--resultados",
        type=Path,
        help=(
            "JSONL onde cada chamada é gravada (padrão: avaliacao/resultados.jsonl; "
            "com --cliente falso: avaliacao/resultados-ensaio.jsonl)."
        ),
    )
    analisador.add_argument(
        "--cliente",
        choices=("real", "falso"),
        default="real",
        help="`falso` ensaia o fluxo inteiro sem rede e sem chave.",
    )
    analisador.add_argument(
        "--so-relatorio",
        action="store_true",
        help="Não chama nada; apenas relê o registro e mostra o comparativo.",
    )
    analisador.add_argument(
        "--limite",
        action="append",
        default=[],
        metavar="MODELO=N",
        help="Substitui o limite diário de um modelo. Pode repetir.",
    )
    analisador.add_argument(
        "--timeout",
        type=float,
        default=TIMEOUT_PADRAO_SEGUNDOS,
        help="Tempo máximo de cada chamada, em segundos.",
    )
    return analisador.parse_args(argv)


def _aplicar_limites(limites: Sequence[str]) -> list[ModeloAvaliado]:
    """Lê os `--limite modelo=N` e devolve os modelos já ajustados."""
    escolhidos = {modelo.identificador: modelo for modelo in MODELOS}

    for bruto in limites:
        identificador, _, valor = bruto.partition("=")
        if identificador not in POR_IDENTIFICADOR or not valor.isdigit():
            conhecidos = ", ".join(POR_IDENTIFICADOR)
            raise SystemExit(
                f"--limite espera MODELO=N, com MODELO entre: {conhecidos}. "
                f"Recebi `{bruto}`."
            )
        escolhidos[identificador] = escolhidos[identificador].com_limite(int(valor))

    return [escolhidos[modelo.identificador] for modelo in MODELOS]


def _relatar_recusa(erro: ProblemaNoConjunto, saida) -> int:
    print("A avaliação não começou: o conjunto ainda não está pronto.", file=saida)
    print(f"  {erro}", file=saida)

    if isinstance(erro, RotulosIncompletos):
        if erro.faltando:
            print(
                "\nPreencha `categoria` e `prioridade` nestes ids:",
                file=saida,
            )
            print(f"  {', '.join(erro.faltando)}", file=saida)
        if erro.invalidos:
            print("\nCorrija o rótulo destes ids:", file=saida)
            print(f"  {', '.join(erro.invalidos)}", file=saida)

    print("\nNenhuma chamada a modelo foi feita.", file=saida)
    return RECUSA


def principal(argv: Sequence[str] | None = None) -> int:
    opcoes = _argumentos(argv)
    saida, erros = sys.stdout, sys.stderr

    try:
        exemplos = carregar_exemplos(opcoes.mensagens)
    except FileNotFoundError:
        print(f"Não encontrei o conjunto em {opcoes.mensagens}.", file=erros)
        return RECUSA
    except ProblemaNoConjunto as erro:
        return _relatar_recusa(erro, erros)

    modelos = _aplicar_limites(opcoes.limite)
    caminho_resultados = opcoes.resultados
    if caminho_resultados is None:
        caminho_resultados = (
            REGISTRO_ENSAIO if opcoes.cliente == "falso" else REGISTRO_PADRAO
        )
    registro = Registro(caminho_resultados)

    try:
        if not opcoes.so_relatorio:
            construir = criar_cliente
            espera = {}
            if opcoes.cliente == "falso":
                from app.ia.falso import ClienteIAFalso

                def construir(_modelo):
                    return ClienteIAFalso()

                # O intervalo existe para respeitar o limite por minuto de cada
                # provedor. Sem provedor, esperar só faria o ensaio demorar.
                espera = {"dormir": lambda _segundos: None}

            resumo = executar(
                exemplos,
                modelos,
                registro,
                construir=construir,
                timeout=opcoes.timeout,
                **espera,
            )
            print(montar_resumo_da_execucao(resumo), file=saida)

        gravados = registro.ler()
    except RegistroCorrompido as erro:
        print(erro, file=erros)
        return RECUSA

    medidas = calcular([modelo.identificador for modelo in modelos], exemplos, gravados)
    print(montar_relatorio(medidas, modelos, len(exemplos)), file=saida)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
