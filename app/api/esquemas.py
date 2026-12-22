"""Formatos JSON aceitos e devolvidos pela API.

Os limites de tamanho valem para a API e são espelhados pela tela em
`frontend/src/api/limites.ts`, conferido por `tests/api/test_limites.py`.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    StringConstraints,
    validate_email,
)
from pydantic_core import PydanticCustomError

from app.formatos import Categoria, Prioridade, StatusTicket

NOME_MAXIMO = 120
# Tamanho máximo de um endereço de e-mail na RFC 5321.
EMAIL_MAXIMO = 254
MENSAGEM_MAXIMA = 4000

LIMITES = {"nome": NOME_MAXIMO, "email": EMAIL_MAXIMO, "mensagem": MENSAGEM_MAXIMA}

CARACTERE_NULO = "caractere_nulo"


def _sem_caractere_nulo(valor: str) -> str:
    """O PostgreSQL recusa o caractere nulo em `text`, então a API o barra antes.

    Sem isto, um texto colado com esse byte passaria pela validação e só falharia no
    INSERT, virando erro 500 no lugar de um aviso no campo.
    """
    if "\x00" in valor:
        raise PydanticCustomError(CARACTERE_NULO, "Caractere nulo no texto.")
    return valor


SemCaractereNulo = AfterValidator(_sem_caractere_nulo)

Nome = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=NOME_MAXIMO),
    SemCaractereNulo,
]


def _endereco_de_email(valor: str) -> str:
    """Normaliza o domínio e recusa o que não for um endereço.

    Vem depois dos limites de tamanho para que um endereço comprido demais seja
    apontado como tal, em vez de ser descrito como um endereço inválido.
    """
    return validate_email(valor)[1]


Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=EMAIL_MAXIMO),
    SemCaractereNulo,
    AfterValidator(_endereco_de_email),
]
Mensagem = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MENSAGEM_MAXIMA),
    SemCaractereNulo,
]


class NovoTicket(BaseModel):
    """Dados enviados pelo formulário público."""

    model_config = ConfigDict(extra="forbid")

    nome: Nome
    email: Email
    mensagem: Mensagem


class TicketCriado(BaseModel):
    """Confirmação do envio. Não depende da IA: o worker classifica depois."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    status: StatusTicket
    criado_em: datetime


class Resolucao(StrEnum):
    """Recorte de resolução do painel. Aberto é o ticket sem `resolvido_em`.

    É só um filtro de consulta, separado do status de triagem, que continua em
    `app.formatos.StatusTicket`.
    """

    ABERTOS = "abertos"
    RESOLVIDOS = "resolvidos"
    TODOS = "todos"


class FiltrosDoPainel(BaseModel):
    """Filtros da listagem, combináveis entre si.

    Um filtro ausente não recorta nada. A resolução sempre recorta, porque o
    painel mostra só os abertos por padrão.
    """

    model_config = ConfigDict(extra="forbid")

    resolucao: Resolucao = Resolucao.ABERTOS
    status: StatusTicket | None = None
    categoria: Categoria | None = None
    prioridade: Prioridade | None = None


class TicketDaLista(BaseModel):
    """Uma linha do painel, com a classificação vigente do ticket.

    `categoria`, `prioridade` e `assunto` ficam nulos enquanto não há
    classificação. `resumo` traz o começo da mensagem, que a tabela mostra no
    lugar do assunto nesse caso, sem carregar a mensagem inteira de cada ticket.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    status: StatusTicket
    criado_em: datetime
    resolvido_em: datetime | None
    categoria: Categoria | None
    prioridade: Prioridade | None
    assunto: str | None
    resumo: str
