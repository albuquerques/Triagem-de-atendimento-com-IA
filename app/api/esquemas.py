"""Formatos JSON aceitos e devolvidos pela API.

Os limites de tamanho valem para a API e são espelhados pela tela em
`frontend/src/api/limites.ts`, conferido por `tests/api/test_limites.py`.
"""

from datetime import datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    StringConstraints,
    validate_email,
)

from app.formatos import StatusTicket

NOME_MAXIMO = 120
# Tamanho máximo de um endereço de e-mail na RFC 5321.
EMAIL_MAXIMO = 254
MENSAGEM_MAXIMA = 4000

LIMITES = {"nome": NOME_MAXIMO, "email": EMAIL_MAXIMO, "mensagem": MENSAGEM_MAXIMA}

Nome = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NOME_MAXIMO)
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
    AfterValidator(_endereco_de_email),
]
Mensagem = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MENSAGEM_MAXIMA),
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
