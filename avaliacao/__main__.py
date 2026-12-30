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

from sqlalchemy.orm import Session

from app.db.conexao import criar_engine
from app.ia.prompt import VERSAO_PROMPT, VERSOES_DE_PROMPT
from avaliacao.busca import (
    CAMINHO_ESPERADOS,
    buscar_com_chaves,
    conferir_base_pronta,
    conferir_esperados,
    medir_busca,
    medir_busca_registrada,
    medir_uso,
)
from avaliacao.execucao import TIMEOUT_PADRAO_SEGUNDOS, executar
from avaliacao.exemplos import (
    CAMINHO_PADRAO,
    ProblemaNoConjunto,
    RotulosIncompletos,
    carregar_exemplos,
)
from avaliacao.metricas import calcular
from avaliacao.modelos import MODELOS, POR_IDENTIFICADOR, ModeloAvaliado, criar_cliente
from avaliacao.relatorio import (
    formatar_acerto,
    montar_relatorio,
    montar_resumo_da_execucao,
)
from avaliacao.resultados import CAMINHO_PADRAO as REGISTRO_PADRAO
from avaliacao.resultados import Registro, RegistroCorrompido
from avaliacao.sem_regra import carregar_perguntas, executar_sondagem, formatar_sondagem

RECUSA = 2
REGISTRO_ENSAIO = REGISTRO_PADRAO.with_name("resultados-ensaio.jsonl")
REGISTRO_ENSAIO_PROMPT_3 = REGISTRO_PADRAO.with_name("resultados-ensaio-prompt-3.jsonl")
REGISTRO_PROMPT_3 = REGISTRO_PADRAO.with_name("resultados-prompt-3.jsonl")
REGISTRO_ENSAIO_PROMPT_4 = REGISTRO_PADRAO.with_name("resultados-ensaio-prompt-4.jsonl")
REGISTRO_PROMPT_4 = REGISTRO_PADRAO.with_name("resultados-prompt-4.jsonl")
REGISTROS_SEM_REGRA = {
    "real": {
        versao: REGISTRO_PADRAO.with_name(f"resultados-sem-regra-prompt-{versao}.jsonl")
        for versao in ("2", "3", "4")
    },
    "falso": {
        versao: REGISTRO_PADRAO.with_name(
            f"resultados-ensaio-sem-regra-prompt-{versao}.jsonl"
        )
        for versao in ("2", "3", "4")
    },
}


def _caminhos_padrao(cliente: str, sem_regra: bool) -> dict[str, Path]:
    if sem_regra:
        return REGISTROS_SEM_REGRA[cliente]
    if cliente == "falso":
        return {
            "2": REGISTRO_ENSAIO,
            "3": REGISTRO_ENSAIO_PROMPT_3,
            "4": REGISTRO_ENSAIO_PROMPT_4,
        }
    return {"2": REGISTRO_PADRAO, "3": REGISTRO_PROMPT_3, "4": REGISTRO_PROMPT_4}


def _historico_padrao(cliente: str, atual: Path) -> list[Registro]:
    caminhos = {
        *_caminhos_padrao(cliente, False).values(),
        *_caminhos_padrao(cliente, True).values(),
    }
    return [Registro(caminho) for caminho in caminhos if caminho != atual]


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
        help="JSONL das chamadas; sem esta opção, o arquivo depende do prompt e do ensaio.",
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
        "--so-busca",
        action="store_true",
        help="Mede somente a busca no PostgreSQL, sem IA.",
    )
    analisador.add_argument("--artigos-esperados", type=Path, default=CAMINHO_ESPERADOS)
    analisador.add_argument(
        "--versao-prompt",
        choices=VERSOES_DE_PROMPT,
        default=VERSAO_PROMPT,
        help=f"Versão do prompt (padrão: {VERSAO_PROMPT}, a que o sistema usa).",
    )
    analisador.add_argument(
        "--sem-regra",
        action="store_true",
        help="Sonda oito perguntas sem regra conhecida; salva a resposta inteira.",
    )
    analisador.add_argument(
        "--modelo", choices=tuple(POR_IDENTIFICADOR), help="Modelo para a sondagem."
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

    if opcoes.sem_regra and not opcoes.modelo:
        print("--sem-regra exige --modelo com um dos modelos conhecidos.", file=erros)
        return RECUSA
    if opcoes.sem_regra and opcoes.so_busca:
        print("Use --sem-regra ou --so-busca, não os dois juntos.", file=erros)
        return RECUSA

    try:
        exemplos = [] if opcoes.sem_regra else carregar_exemplos(opcoes.mensagens)
        perguntas = carregar_perguntas() if opcoes.sem_regra else []
    except FileNotFoundError:
        caminho = "avaliacao/perguntas_sem_regra.csv" if opcoes.sem_regra else opcoes.mensagens
        print(f"Não encontrei o conjunto em {caminho}.", file=erros)
        return RECUSA
    except ProblemaNoConjunto as erro:
        return _relatar_recusa(erro, erros)

    modelos = _aplicar_limites(opcoes.limite)
    if opcoes.modelo:
        modelos = [modelo for modelo in modelos if modelo.identificador == opcoes.modelo]
    if opcoes.so_busca:
        try:
            esperados = conferir_esperados(exemplos, opcoes.artigos_esperados)
            engine = criar_engine()
            try:
                with Session(engine) as sessao:
                    medida, sem_regra = medir_busca(sessao, exemplos, esperados)
            finally:
                engine.dispose()
        except (FileNotFoundError, KeyError, ValueError) as erro:
            print(f"Não foi possível medir a busca: {erro}", file=erros)
            return RECUSA
        print(
            f"Mensagens com regra esperada entre as 3: {formatar_acerto(medida)}. "
            f"{sem_regra} mensagem(ns) sem regra aplicável.",
            file=saida,
        )
        return 0
    caminho_resultados = opcoes.resultados or _caminhos_padrao(
        opcoes.cliente, opcoes.sem_regra
    )[opcoes.versao_prompt]
    registro = Registro(caminho_resultados)

    try:
        historico_cota = [
            resultado
            for outro in (
                _historico_padrao(opcoes.cliente, caminho_resultados)
                if opcoes.resultados is None or opcoes.sem_regra
                else []
            )
            for resultado in outro.ler()
        ]
        if not opcoes.so_relatorio:

            def construir(modelo):
                return criar_cliente(modelo, versao_prompt=opcoes.versao_prompt)

            espera = {}
            if opcoes.cliente == "falso":
                from app.ia.falso import ClienteIAFalso

                def construir(_modelo):
                    return ClienteIAFalso()

                # O intervalo existe para respeitar o limite por minuto de cada
                # provedor. Sem provedor, esperar só faria o ensaio demorar.
                espera = {"dormir": lambda _segundos: None}

            engine = criar_engine() if opcoes.versao_prompt in ("3", "4") else None

            def buscar(mensagem):
                with Session(engine) as sessao:
                    return buscar_com_chaves(sessao, mensagem)

            try:
                if engine is not None:
                    try:
                        esperados = conferir_esperados(
                            (
                                carregar_exemplos(CAMINHO_PADRAO)
                                if opcoes.sem_regra
                                else exemplos
                            ),
                            opcoes.artigos_esperados,
                        )
                    except (FileNotFoundError, ValueError) as erro:
                        raise ProblemaNoConjunto(
                            f"Confira o arquivo de regras esperadas: {erro}"
                        ) from erro
                    with Session(engine) as sessao:
                        conferir_base_pronta(sessao, esperados)
                if opcoes.sem_regra:
                    resumos = [
                        executar_sondagem(
                            perguntas,
                            modelo,
                            registro,
                            construir,
                            timeout=opcoes.timeout,
                            versao_prompt=opcoes.versao_prompt,
                            buscar=buscar if engine is not None else None,
                            historico_cota=historico_cota,
                            **espera,
                        )
                        for modelo in modelos
                    ]
                    from avaliacao.execucao import ResumoDaExecucao

                    resumo = ResumoDaExecucao(por_modelo=resumos)
                else:
                    resumo = executar(
                        exemplos,
                        modelos,
                        registro,
                        construir=construir,
                        timeout=opcoes.timeout,
                        versao_prompt=opcoes.versao_prompt,
                        buscar=buscar if engine is not None else None,
                        historico_cota=historico_cota,
                        **espera,
                    )
            except ProblemaNoConjunto as erro:
                return _relatar_recusa(erro, erros)
            finally:
                if engine is not None:
                    engine.dispose()
            print(montar_resumo_da_execucao(resumo), file=saida)

        if opcoes.sem_regra:
            print(formatar_sondagem(registro.ler(), modelos[0].identificador), file=saida)
            print(f"Registro: {caminho_resultados}", file=saida)
            return 0
        gravados = [*registro.ler(), *historico_cota]
    except RegistroCorrompido as erro:
        print(erro, file=erros)
        return RECUSA

    try:
        esperados = (
            conferir_esperados(exemplos, opcoes.artigos_esperados)
            if any(r.versao_prompt in ("3", "4") and r.pergunta is None for r in gravados)
            else None
        )
    except (FileNotFoundError, KeyError, ValueError) as erro:
        print(f"Não foi possível montar o relatório: {erro}", file=erros)
        return RECUSA
    for versao in ("2", "3", "4"):
        medidas = calcular(
            [m.identificador for m in modelos],
            exemplos,
            [r for r in gravados if r.pergunta is None],
            versao,
        )
        print(
            f"Prompt {versao}\n" + montar_relatorio(medidas, modelos, len(exemplos)),
            file=saida,
        )
        if versao in ("3", "4") and esperados is not None:
            for modelo in modelos:
                busca = medir_busca_registrada(
                    exemplos, esperados, gravados, modelo.identificador, versao
                )
                uso = medir_uso(
                    exemplos, esperados, gravados, modelo.identificador, versao
                )
                print(
                    f"{modelo.nome}: mensagens com regra esperada entre as 3 "
                    f"{busca.acertos}/{busca.total}",
                    file=saida,
                )
                print(
                    f"{modelo.nome}: regra usada certa {uso.acertos}/{uso.total}",
                    file=saida,
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
