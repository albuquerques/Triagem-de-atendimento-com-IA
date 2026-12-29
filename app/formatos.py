"""Valores compartilhados entre persistência, API e classificação."""

from enum import StrEnum

# Limite de caracteres de uma mensagem no Telegram. A API e o banco usam o mesmo
# número, porque a mensagem chega pelos dois caminhos: a resposta do atendente
# passa pela API e a do cliente é gravada pelo processo do Telegram.
TEXTO_MAXIMO = 4096

# Limites de um artigo da base de conhecimento. O título cabe em uma linha da
# lista do painel; o conteúdo é o que vai dentro do prompt, e três artigos no
# limite ainda deixam espaço para a mensagem do cliente.
TITULO_DE_ARTIGO_MAXIMO = 120
CONTEUDO_DE_ARTIGO_MAXIMO = 2000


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


class CanalTicket(StrEnum):
    """Por onde o ticket chegou. Decide quem pode receber uma resposta pelo sistema."""

    FORMULARIO = "formulario"
    TELEGRAM = "telegram"


class AutorMensagem(StrEnum):
    """Quem escreveu a mensagem da conversa.

    `sistema` é o que o próprio Encaminha escreve no lugar de uma pessoa, como o
    aviso de formato não aceito que o processo do Telegram devolve ao cliente.
    """

    CLIENTE = "cliente"
    ATENDENTE = "atendente"
    SISTEMA = "sistema"


class EstadoDeEnvio(StrEnum):
    """Situação da entrega de uma mensagem que sai do Encaminha.

    Fica nulo nas mensagens que chegaram de fora: elas não têm o que entregar.
    `enviando` marca a mensagem que o processo do Telegram reservou, para dois
    processos não entregarem a mesma resposta.
    """

    PENDENTE = "pendente"
    ENVIANDO = "enviando"
    ENVIADO = "enviado"
    FALHOU = "falhou"
