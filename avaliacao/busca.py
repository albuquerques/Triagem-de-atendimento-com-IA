"""Medição local da busca e da regra realmente usada, sem chamada à IA."""

import csv
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.conhecimento.busca import ArtigoEncontrado, buscar_artigos
from app.db.modelos import Artigo
from avaliacao.exemplos import Exemplo, ProblemaNoConjunto
from avaliacao.metricas import Acerto
from avaliacao.resultados import Resultado, vigentes

CAMINHO_ESPERADOS = Path(__file__).with_name("artigos_esperados.csv")


def conferir_base_pronta(sessao: Session, esperados: dict[str, set[str]]) -> None:
    """Impede uma rodada dos prompts com regras sem a base ativa do gabarito."""
    if not inspect(sessao.connection()).has_table("artigos"):
        raise ProblemaNoConjunto(
            "A tabela `artigos` não existe. Aplique as migrações e execute "
            "`python -m app.carregar_regras`."
        )

    exigidas = set().union(*esperados.values())
    encontradas = dict(
        sessao.execute(
            select(Artigo.chave, Artigo.ativo).where(Artigo.chave.in_(exigidas))
        ).all()
    )
    ausentes = sorted(exigidas - encontradas.keys())
    inativas = sorted(chave for chave, ativa in encontradas.items() if not ativa)
    pendencias = []
    if ausentes:
        descricao = (
            f"Falta a regra {ausentes[0]}"
            if len(ausentes) == 1
            else f"Faltam {len(ausentes)} regras: {', '.join(ausentes)}"
        )
        pendencias.append(
            f"{descricao} na tabela `artigos`. Execute `python -m app.carregar_regras`."
        )
    if inativas:
        descricao = (
            f"A regra {inativas[0]} existe, mas está desativada"
            if len(inativas) == 1
            else f"As regras {', '.join(inativas)} existem, mas estão desativadas"
        )
        orientacao = "reativá-la" if len(inativas) == 1 else "reativá-las"
        pendencias.append(
            f"{descricao}; é preciso {orientacao} na Base de conhecimento do painel."
        )
    if pendencias:
        raise ProblemaNoConjunto(" ".join(pendencias))


def carregar_esperados(caminho: Path = CAMINHO_ESPERADOS) -> dict[str, set[str]]:
    with caminho.open(encoding="utf-8", newline="") as aberto:
        leitor = csv.DictReader(aberto)
        if leitor.fieldnames != ["id", "artigos_esperados"]:
            raise ValueError("Cabeçalho esperado: id,artigos_esperados")
        linhas = {
            linha["id"]: set(filter(None, linha["artigos_esperados"].split(";")))
            for linha in leitor
        }
    return linhas


def conferir_esperados(
    exemplos: Sequence[Exemplo], caminho: Path = CAMINHO_ESPERADOS
) -> dict[str, set[str]]:
    """Exige uma linha por exemplo antes de calcular busca ou uso de regra."""
    esperados = carregar_esperados(caminho)
    ids = {exemplo.id for exemplo in exemplos}
    faltando = sorted(ids - set(esperados))
    extras = sorted(set(esperados) - ids)
    if faltando or extras:
        raise ValueError(
            "Ids de artigos esperados diferem dos exemplos. "
            f"Faltando: {', '.join(faltando) or 'nenhum'}; "
            f"extras: {', '.join(extras) or 'nenhum'}."
        )
    return esperados


def buscar_com_chaves(
    sessao: Session, mensagem: str
) -> tuple[list[ArtigoEncontrado], dict[int, str]]:
    artigos = buscar_artigos(sessao, mensagem)
    ids = [artigo.id for artigo in artigos]
    chaves = dict(
        sessao.execute(select(Artigo.id, Artigo.chave).where(Artigo.id.in_(ids))).all()
    )
    return artigos, {id_: chave or f"id:{id_}" for id_, chave in chaves.items()}


def medir_busca(
    sessao: Session, exemplos: Sequence[Exemplo], esperados: dict[str, set[str]]
) -> tuple[Acerto, int]:
    """Conta mensagens com ao menos uma regra esperada entre as três."""
    acertos = total = sem_regra = 0
    for exemplo in exemplos:
        alvo = esperados[exemplo.id]
        if not alvo:
            sem_regra += 1
            continue
        artigos, chaves = buscar_com_chaves(sessao, exemplo.mensagem)
        encontrados = {chaves[a.id] for a in artigos}
        acertos += int(bool(alvo & encontrados))
        total += 1
    return Acerto(acertos, total), sem_regra


def medir_uso(
    exemplos: Sequence[Exemplo],
    esperados: dict[str, set[str]],
    resultados: Sequence[Resultado],
    modelo: str,
    versao_prompt: str = "3",
) -> Acerto:
    """Uso correto exige regra aplicável; sem regra esperada, lista vazia."""
    por_id = {
        r.exemplo: r
        for r in vigentes(resultados)
        if r.modelo == modelo and r.versao_prompt == versao_prompt and r.classificou
    }
    acertos = total = 0
    for exemplo in exemplos:
        resultado = por_id.get(exemplo.id)
        if resultado is None:
            continue
        alvo = esperados[exemplo.id]
        usados = set(resultado.artigos_usados)
        acertos += int(usados <= alvo and bool(usados) == bool(alvo))
        total += 1
    return Acerto(acertos, total)


def medir_busca_registrada(
    exemplos: Sequence[Exemplo],
    esperados: dict[str, set[str]],
    resultados: Sequence[Resultado],
    modelo: str,
    versao_prompt: str = "3",
) -> Acerto:
    """Mede os três resultados guardados junto das chamadas do prompt escolhido."""
    por_id = {
        r.exemplo: r
        for r in vigentes(resultados)
        if r.modelo == modelo and r.versao_prompt == versao_prompt
    }
    acertos = total = 0
    for exemplo in exemplos:
        resultado = por_id.get(exemplo.id)
        if resultado is None:
            continue
        alvo = esperados[exemplo.id]
        if alvo:
            acertos += int(bool(alvo & set(resultado.artigos_oferecidos)))
            total += 1
    return Acerto(acertos, total)
