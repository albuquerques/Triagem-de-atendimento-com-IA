"""Leitura e carga das regras iniciais do arquivo versionado.

As regras ficam em `regras_iniciais.json`, no repositório, para nascerem iguais
em qualquer instalação. Cada uma tem uma chave estável, e a carga só insere a
chave que ainda não existe: rodar o comando de novo não duplica nem desfaz o que
foi editado pelo painel, que é quem manda depois da primeira carga.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.modelos import Artigo
from app.formatos import (
    CONTEUDO_DE_ARTIGO_MAXIMO,
    TITULO_DE_ARTIGO_MAXIMO,
    Categoria,
)

CAMINHO_PADRAO = Path(__file__).resolve().parent / "regras_iniciais.json"
CAMPOS = ("chave", "titulo", "conteudo", "categoria")


class RegraInvalida(Exception):
    """O arquivo das regras iniciais não serve; nada é gravado."""


@dataclass(frozen=True)
class RegraInicial:
    """Uma regra do arquivo versionado, já conferida."""

    chave: str
    titulo: str
    conteudo: str
    categoria: Categoria | None


@dataclass(frozen=True)
class ResultadoDaCarga:
    """O que a carga fez. `mantidas` são as chaves que já existiam."""

    criadas: list[str]
    mantidas: list[str]


def _conferir(bruta: dict, posicao: int) -> RegraInicial:
    faltando = sorted(set(CAMPOS) - set(bruta))
    if faltando or set(bruta) - set(CAMPOS):
        esperado = ", ".join(CAMPOS)
        raise RegraInvalida(
            f"A regra na posição {posicao} precisa ter exatamente estes campos:"
            f" {esperado}."
        )

    chave = (bruta["chave"] or "").strip()
    titulo = (bruta["titulo"] or "").strip()
    conteudo = (bruta["conteudo"] or "").strip()
    if not chave or not titulo or not conteudo:
        raise RegraInvalida(
            f"A regra na posição {posicao} tem chave, título ou conteúdo em branco."
        )
    if len(titulo) > TITULO_DE_ARTIGO_MAXIMO:
        raise RegraInvalida(
            f"O título de `{chave}` passa de {TITULO_DE_ARTIGO_MAXIMO} caracteres."
        )
    if len(conteudo) > CONTEUDO_DE_ARTIGO_MAXIMO:
        raise RegraInvalida(
            f"O conteúdo de `{chave}` passa de {CONTEUDO_DE_ARTIGO_MAXIMO} caracteres."
        )

    categoria = bruta["categoria"]
    if categoria is not None:
        try:
            categoria = Categoria(categoria)
        except ValueError as erro:
            conhecidas = ", ".join(Categoria)
            raise RegraInvalida(
                f"A categoria de `{chave}` precisa ser nula ou uma destas:"
                f" {conhecidas}."
            ) from erro

    return RegraInicial(
        chave=chave, titulo=titulo, conteudo=conteudo, categoria=categoria
    )


def ler_regras(caminho: Path | str = CAMINHO_PADRAO) -> list[RegraInicial]:
    """Lê o arquivo versionado, ou recusa dizendo o que está fora do formato."""
    bruto = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if not isinstance(bruto, list) or not bruto:
        raise RegraInvalida("O arquivo precisa ter uma lista de regras.")

    regras = [_conferir(regra, posicao) for posicao, regra in enumerate(bruto, start=1)]

    chaves = [regra.chave for regra in regras]
    repetidas = sorted({chave for chave in chaves if chaves.count(chave) > 1})
    if repetidas:
        raise RegraInvalida(f"Chave(s) repetida(s): {', '.join(repetidas)}.")

    return regras


def carregar_regras(
    sessao: Session, regras: list[RegraInicial] | None = None
) -> ResultadoDaCarga:
    """Insere as regras que ainda não existem e deixa as outras como estão.

    Não atualiza o que já está gravado: depois da primeira carga, quem manda na
    redação de uma regra é o painel, e sobrescrever apagaria o ajuste de quem
    atende. Também não desativa nem apaga nada.
    """
    if regras is None:
        regras = ler_regras()

    existentes = set(
        sessao.scalars(select(Artigo.chave).where(Artigo.chave.is_not(None)))
    )
    criadas: list[str] = []
    mantidas: list[str] = []

    for regra in regras:
        if regra.chave in existentes:
            mantidas.append(regra.chave)
            continue
        sessao.add(
            Artigo(
                chave=regra.chave,
                titulo=regra.titulo,
                conteudo=regra.conteudo,
                categoria=regra.categoria,
            )
        )
        criadas.append(regra.chave)

    return ResultadoDaCarga(criadas=criadas, mantidas=mantidas)
