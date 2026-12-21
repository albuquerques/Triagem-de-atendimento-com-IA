"""Valores compartilhados entre persistência, API e classificação."""

from enum import StrEnum


class Categoria(StrEnum):
    FINANCEIRO = "financeiro"
    ACESSO_CONTA = "acesso_conta"
    CANCELAMENTO = "cancelamento"
    PROBLEMA_TECNICO = "problema_tecnico"
    OUTROS = "outros"


class Prioridade(StrEnum):
    BAIXA = "baixa"
    MEDIA = "media"
    ALTA = "alta"


class StatusTicket(StrEnum):
    PENDENTE = "pendente"
    CLASSIFICADO = "classificado"
    REVISAO_MANUAL = "revisao_manual"


class OrigemClassificacao(StrEnum):
    IA = "ia"
    MANUAL = "manual"
