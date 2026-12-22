"""Configuração compartilhada pelos dois processos."""

from os import environ
from typing import Literal

from pydantic import BaseModel, Field, PositiveInt

from app.ia.contrato import TextoObrigatorio

DURACAO_RESERVA_SEGUNDOS = 300
MAXIMO_TENTATIVAS = 3


class Configuracao(BaseModel):
    ia_cliente: Literal["falso", "gemini"] = "falso"
    ia_modelo: TextoObrigatorio = "gemini-3.8-flash"
    worker_intervalo_consulta_segundos: PositiveInt = 2
    worker_reagendamento_segundos: PositiveInt = 300
    ia_timeout_total_segundos: int = Field(
        default=60, gt=0, lt=DURACAO_RESERVA_SEGUNDOS
    )

    @property
    def ia_timeout_chamada_segundos(self) -> float:
        return self.ia_timeout_total_segundos / 2


def ler_configuracao() -> Configuracao:
    return Configuracao.model_validate(
        {
            campo: environ[campo.upper()]
            for campo in Configuracao.model_fields
            if campo.upper() in environ
        }
    )
