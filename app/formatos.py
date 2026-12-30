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

# Piso de tamanho da senha do painel. Com `scrypt` e limite de tentativas, o que
# ainda derruba um login é senha curta, e 12 é o mínimo que vale a pena cobrar de
# quem a digita uma vez por semana.
SENHA_MINIMA = 12
# Teto da senha. Não é exigência de segurança, é defesa do `scrypt`: ele deriva
# sobre a senha inteira, então um campo sem teto deixaria qualquer um mandar
# megabytes e pagar o processo com eles. 128 cabe em qualquer frase-senha.
SENHA_MAXIMA = 128
# O nome de usuário cabe no canto da tela e na linha de log.
NOME_DE_USUARIO_MAXIMO = 60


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


class TipoDeLimite(StrEnum):
    """O que cada linha de `limites_de_acesso` está contando.

    São três baldes diferentes e não se somam: o par usuário + IP segura quem
    tenta adivinhar uma senha, o IP sozinho segura quem varre vários nomes do
    mesmo lugar, e o do formulário segura quem despeja ticket.
    """

    LOGIN_USUARIO_IP = "login_usuario_ip"
    LOGIN_IP = "login_ip"
    FORMULARIO_IP = "formulario_ip"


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
