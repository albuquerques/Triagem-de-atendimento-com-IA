"""Busca das regras que combinam com a mensagem do cliente.

Usa a busca textual do PostgreSQL na configuração `portuguese`, que já conhece
as palavras vazias e os radicais do idioma. Sem extensão do PostgreSQL e sem
dependência nova: o banco resolve isso sozinho.

As palavras da mensagem são unidas por OU. Com E, bastaria uma palavra fora do
vocabulário da base para a busca não devolver nada, e a mensagem de um cliente é
quase sempre mais comprida que a regra que a responde. O OU encontra a regra
certa e deixa a ordenação separar o que importa: o título pesa mais que o
conteúdo, e o limite de três segura o tamanho do prompt.

Uma mensagem sem palavra útil, como “oi”, não casa com artigo nenhum e devolve
lista vazia. A classificação segue normalmente, sem regra.

Limitação conhecida: a configuração `portuguese` distingue o acento na maior
parte das palavras, então “vídeo” e “video” não se encontram. Em algumas, como
“cobrança”, o radical do idioma corta a terminação antes de o acento importar, e
as duas escritas casam. Ignorar o acento em todas pediria a extensão `unaccent`,
que está fora do escopo da v1.
"""

from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from app.db.modelos import CONFIGURACAO_DE_BUSCA, Artigo

# Quantas regras vão para o prompt. Três cobrem o caso de uma mensagem que
# mistura assuntos sem encher o prompt de texto que a IA não vai usar.
LIMITE_DE_RESULTADOS = 3


@dataclass(frozen=True)
class ArtigoEncontrado:
    """Uma regra ativa que casou com a mensagem, na ordem da busca."""

    id: int
    titulo: str
    conteudo: str


def _consulta_em_ou(mensagem: str):
    """Monta a consulta textual com as palavras da mensagem unidas por OU.

    `plainto_tsquery` trata a mensagem inteira como texto: ele descarta a
    pontuação em vez de interpretá-la, então um hífen ou umas aspas no meio da
    frase do cliente não viram operador de busca. O que ele devolve une as
    palavras por E, e a troca no texto da consulta passa isso para OU.

    Mensagem só com palavras vazias vira uma consulta vazia, que não casa com
    nada — é o caso do “oi”.
    """
    em_e = sa.func.plainto_tsquery(CONFIGURACAO_DE_BUSCA, mensagem)
    return sa.cast(
        sa.func.replace(sa.cast(em_e, sa.Text), " & ", " | "), TSQUERY
    )


def buscar_artigos(
    sessao: Session, mensagem: str, *, limite: int = LIMITE_DE_RESULTADOS
) -> list[ArtigoEncontrado]:
    """As regras ativas que combinam com a mensagem, da mais relevante para a menos.

    Devolve no máximo `limite` regras e lista vazia quando nada combina. O
    desempate pelo `id` mantém a ordem estável entre duas chamadas iguais, que é
    o que permite medir a busca.
    """
    if not mensagem.strip():
        return []

    consulta_textual = _consulta_em_ou(mensagem)
    peso = sa.func.ts_rank(Artigo.busca, consulta_textual).label("peso")
    consulta = (
        sa.select(Artigo.id, Artigo.titulo, Artigo.conteudo, peso)
        .where(Artigo.ativo, Artigo.busca.bool_op("@@")(consulta_textual))
        .order_by(peso.desc(), Artigo.id)
        .limit(limite)
    )

    return [
        ArtigoEncontrado(id=linha.id, titulo=linha.titulo, conteudo=linha.conteudo)
        for linha in sessao.execute(consulta)
    ]
