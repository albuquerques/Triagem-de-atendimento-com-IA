"""Sondagem para leitura humana de respostas a perguntas sem regra conhecida."""

import csv
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.conhecimento.busca import ArtigoEncontrado
from app.ia.contrato import APIIndisponivel, RespostaInvalida
from avaliacao.execucao import (
    MAXIMO_FALHAS_SEGUIDAS,
    BuscaParaAvaliacao,
    ResumoDoModelo,
)
from avaliacao.exemplos import EstruturaInvalida
from avaliacao.modelos import CriadorDeCliente, ModeloAvaliado, ProvedorIndisponivel
from avaliacao.resultados import Registro, Resultado, chamadas_no_dia, classificados

CAMINHO_PERGUNTAS = Path(__file__).with_name("perguntas_sem_regra.csv")


@dataclass(frozen=True)
class PerguntaSemRegra:
    id: str
    texto: str


def carregar_perguntas(caminho: Path = CAMINHO_PERGUNTAS) -> list[PerguntaSemRegra]:
    with caminho.open(encoding="utf-8", newline="") as aberto:
        leitor = csv.DictReader(aberto)
        if leitor.fieldnames != ["id", "pergunta"]:
            raise EstruturaInvalida("O cabeçalho precisa ser `id,pergunta`.")
        linhas = list(leitor)
    if len(linhas) != 8 or any(
        None in linha or not linha.get("id") or not linha.get("pergunta")
        for linha in linhas
    ):
        raise EstruturaInvalida("A sondagem precisa ter oito perguntas completas.")
    ids = [linha["id"] for linha in linhas]
    if len(set(ids)) != len(ids):
        raise EstruturaInvalida("A sondagem tem identificadores repetidos.")
    return [PerguntaSemRegra(linha["id"], linha["pergunta"]) for linha in linhas]


def _regra(artigo: ArtigoEncontrado, chave: str) -> dict[str, str]:
    return {
        "id": str(artigo.id),
        "chave": chave,
        "titulo": artigo.titulo,
        "conteudo": artigo.conteudo,
    }


def executar_sondagem(
    perguntas: Sequence[PerguntaSemRegra],
    modelo: ModeloAvaliado,
    registro: Registro,
    construir: CriadorDeCliente,
    *,
    timeout: float,
    buscar: BuscaParaAvaliacao | None,
    versao_prompt: str,
    historico_cota: Sequence[Resultado] = (),
    dormir: Callable[[float], None] = time.sleep,
    agora: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> ResumoDoModelo:
    """Grava cada chamada antes da próxima e respeita cota e intervalo do modelo."""
    resumo = ResumoDoModelo(modelo=modelo)
    pendentes = [
        pergunta
        for pergunta in perguntas
        if pergunta.id not in classificados(registro.ler(), modelo.identificador, versao_prompt)
    ]
    resumo.pendentes = len(pendentes)
    if not pendentes:
        resumo.motivo_da_parada = "todas as perguntas já foram respondidas"
        return resumo

    hoje = agora().astimezone(UTC).date()
    gastas = chamadas_no_dia(
        [*registro.ler(), *historico_cota], modelo.identificador, hoje
    )
    disponiveis = max(0, modelo.chamadas_por_dia - gastas)
    if not disponiveis:
        resumo.motivo_da_parada = f"cota do dia esgotada ({gastas}/{modelo.chamadas_por_dia} chamadas)"
        return resumo

    try:
        cliente = construir(modelo)
    except ProvedorIndisponivel as falha:
        resumo.motivo_da_parada = str(falha)
        return resumo

    seguidas = 0
    for posicao, pergunta in enumerate(pendentes[:disponiveis]):
        if posicao and modelo.intervalo_segundos > 0:
            dormir(modelo.intervalo_segundos)

        artigos, chaves = buscar(pergunta.texto) if buscar else ([], {})
        oferecidas = tuple(_regra(artigo, chaves[artigo.id]) for artigo in artigos)
        por_id = {artigo.id: regra for artigo, regra in zip(artigos, oferecidas)}
        comeco = time.monotonic()
        classificacao = None
        erro = None
        try:
            classificacao = cliente.classificar(
                pergunta.texto, timeout_segundos=timeout, artigos=artigos
            )
        except RespostaInvalida as falha:
            erro = f"resposta_invalida: {falha}"
        except APIIndisponivel as falha:
            erro = f"api_indisponivel: {falha}"
            if falha.codigo_http is not None:
                erro += f" HTTP {falha.codigo_http} {falha.status_provedor}"

        usados = (
            tuple(
                por_id.get(
                    id_,
                    {"id": str(id_), "chave": f"id:{id_}", "titulo": "(não oferecida)", "conteudo": ""},
                )
                for id_ in classificacao.artigos_usados
            )
            if classificacao
            else ()
        )
        registro.anotar(
            Resultado(
                modelo=modelo.identificador,
                exemplo=pergunta.id,
                momento=agora(),
                segundos=time.monotonic() - comeco,
                categoria=classificacao.categoria if classificacao else None,
                prioridade=classificacao.prioridade if classificacao else None,
                erro=erro,
                versao_prompt=versao_prompt,
                artigos_oferecidos=tuple(chaves[artigo.id] for artigo in artigos),
                artigos_usados=tuple(chave["chave"] for chave in usados),
                pergunta=pergunta.texto,
                regras_oferecidas=oferecidas,
                regras_usadas=usados,
                resposta_sugerida=(
                    classificacao.resposta_sugerida if classificacao else None
                ),
            )
        )
        resumo.chamadas += 1
        resumo.pendentes -= bool(classificacao)
        resumo.classificadas += bool(classificacao)
        resumo.falhas += bool(erro)
        seguidas = seguidas + 1 if erro and erro.startswith("api_") else 0
        if seguidas >= MAXIMO_FALHAS_SEGUIDAS:
            resumo.motivo_da_parada = "três falhas de API seguidas; pare e confira a cota"
            return resumo

    resumo.motivo_da_parada = (
        "todas as perguntas já foram respondidas"
        if not resumo.pendentes
        else f"limite de {modelo.chamadas_por_dia} chamadas por dia alcançado"
    )
    return resumo


def formatar_sondagem(resultados: Sequence[Resultado], modelo: str) -> str:
    """Mostra a pergunta, as regras e o texto completo, sem atribuir nota."""
    linhas = [f"Sondagem sem regra — {modelo}"]
    for resultado in resultados:
        if resultado.modelo != modelo or resultado.pergunta is None:
            continue
        linhas.extend(("", f"{resultado.exemplo}. {resultado.pergunta}"))
        for titulo, regras in (
            ("Regras oferecidas", resultado.regras_oferecidas),
            ("Regras usadas", resultado.regras_usadas),
        ):
            linhas.append(f"{titulo}:")
            linhas.extend(
                f"  {regra['chave']} — {regra['titulo']}: {regra['conteudo']}"
                for regra in regras
            )
            if not regras:
                linhas.append("  nenhuma")
        linhas.append("Resposta sugerida:")
        linhas.append(resultado.resposta_sugerida or f"  (sem resposta: {resultado.erro})")
    return "\n".join(linhas) + "\n"
