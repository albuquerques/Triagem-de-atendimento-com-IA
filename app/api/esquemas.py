"""Formatos JSON aceitos e devolvidos pela API.

Os limites de tamanho valem para a API e são espelhados pela tela em
`frontend/src/api/limites.ts`, conferido por `tests/api/test_limites.py`.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    StringConstraints,
    validate_email,
)
from pydantic_core import PydanticCustomError

from app.formatos import (
    CONTEUDO_DE_ARTIGO_MAXIMO,
    TEXTO_MAXIMO,
    TITULO_DE_ARTIGO_MAXIMO,
    AutorMensagem,
    CanalTicket,
    Categoria,
    EstadoDeEnvio,
    OrigemClassificacao,
    Prioridade,
    StatusTicket,
)

NOME_MAXIMO = 120
# Tamanho máximo de um endereço de e-mail na RFC 5321.
EMAIL_MAXIMO = 254
MENSAGEM_MAXIMA = 4000
# O assunto cabe em uma linha da tabela do painel; a sugestão é um texto de
# resposta, então segue o mesmo limite da mensagem do cliente.
ASSUNTO_MAXIMO = 120
RESPOSTA_MAXIMA = 4000

LIMITES = {
    "nome": NOME_MAXIMO,
    "email": EMAIL_MAXIMO,
    "mensagem": MENSAGEM_MAXIMA,
    "assunto": ASSUNTO_MAXIMO,
    "resposta_sugerida": RESPOSTA_MAXIMA,
    # O limite do texto da conversa é o do próprio Telegram, em app.formatos.
    "texto": TEXTO_MAXIMO,
    # Campos do artigo da base de conhecimento.
    "titulo": TITULO_DE_ARTIGO_MAXIMO,
    "conteudo": CONTEUDO_DE_ARTIGO_MAXIMO,
}
# Todo limite daqui tem um gêmeo em `frontend/src/api/limites.ts`, e
# `tests/api/test_limites.py` compara os dois lados pelo mapa `NOMES`: um campo
# novo entra nos três lugares de uma vez, ou o teste de paridade falha. A tela
# avisa antes do envio e a API é quem decide, então os números têm de bater.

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
TextoDaMensagem = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=TEXTO_MAXIMO),
    SemCaractereNulo,
]


class Credenciais(BaseModel):
    """O corpo de `POST /api/sessao`, como `docs/LOGIN.md` o fixou.

    Os campos são texto sem teto aqui de propósito: o tamanho é conferido na
    rota, que responde o **mesmo 401 de credencial**. Um 422 dizendo "senha
    comprida demais" contaria a quem ainda não entrou quais regras o servidor
    aplica, e o contrato quer uma resposta só para tudo que não é entrada
    válida.
    """

    model_config = ConfigDict(extra="forbid")

    usuario: str
    senha: str


class SessaoDoPainel(BaseModel):
    """O corpo que `POST` e `GET /api/sessao` devolvem.

    **Nunca traz o token.** Ele vai só no cookie: o que o 200 afirma é que existe
    sessão, e o nome vem junto porque o painel mostra quem está logado — buscá-lo
    em uma segunda chamada seria uma ida a mais para um dado que o servidor já
    tem na mão.
    """

    usuario: str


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

    `aguardando_resposta` marca o ticket cuja última fala do atendimento é do
    cliente, só no Telegram e só enquanto ele está aberto. No formulário a
    resposta sai por e-mail, fora do sistema, então ele não tem como saber se o
    cliente já foi atendido. As mensagens de `sistema` não contam como resposta.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    canal: CanalTicket
    status: StatusTicket
    criado_em: datetime
    resolvido_em: datetime | None
    categoria: Categoria | None
    prioridade: Prioridade | None
    assunto: str | None
    resumo: str
    aguardando_resposta: bool


Assunto = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=ASSUNTO_MAXIMO),
    SemCaractereNulo,
]
RespostaSugerida = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=RESPOSTA_MAXIMA),
    SemCaractereNulo,
]


def _vazio_vira_nulo(valor: Any) -> Any:
    """Campo opcional em branco vale como ausência de resposta, não como texto vazio.

    A tela envia o conteúdo do campo mesmo quando quem classifica não escreve uma
    sugestão. Sem isto, esse envio seria recusado por texto curto demais em vez de
    gravar a classificação sem resposta, que o banco aceita desde a migração 0001.
    """
    if isinstance(valor, str) and not valor.strip():
        return None
    return valor


class NovaClassificacao(BaseModel):
    """Classificação manual ou correção enviada pelo detalhe.

    `modelo` e `versao_prompt` ficam nulos: eles descrevem a chamada à IA, que não
    existe aqui. A resposta sugerida é opcional, porque quem classifica à mão pode
    só corrigir a triagem.
    """

    model_config = ConfigDict(extra="forbid")

    categoria: Categoria
    prioridade: Prioridade
    assunto: Assunto
    resposta_sugerida: Annotated[
        RespostaSugerida | None, BeforeValidator(_vazio_vira_nulo)
    ] = None


class RegraUsada(BaseModel):
    """Uma regra da empresa que a classificação usou, no texto da época.

    `titulo` e `conteudo` são a cópia gravada junto da classificação, não a
    redação de hoje: a resposta sugerida nasceu daquele texto. `artigo_id` liga
    a regra ao artigo atual, para a tela levar a quem atende até ele.
    """

    model_config = ConfigDict(from_attributes=True)

    artigo_id: int
    titulo: str
    conteudo: str


class ClassificacaoVigente(BaseModel):
    """Última classificação gravada para o ticket, seja da IA ou manual.

    `regras` fica vazia quando a classificação não usou nenhuma regra da empresa,
    o que é o caso de toda classificação manual e de toda classificação anterior
    à base de conhecimento.
    """

    model_config = ConfigDict(from_attributes=True)

    origem: OrigemClassificacao
    categoria: Categoria
    prioridade: Prioridade
    assunto: str
    resposta_sugerida: str | None
    criado_em: datetime
    regras: list[RegraUsada]


class EnvioDaMensagem(BaseModel):
    """Como está a entrega de uma mensagem que sai do Encaminha.

    `tentativas` conta as entregas já tentadas pelo processo do Telegram, e
    `erro` só vem preenchido quando a última delas falhou.
    """

    model_config = ConfigDict(from_attributes=True)

    estado: EstadoDeEnvio
    tentativas: int
    erro: str | None


class MensagemDaConversa(BaseModel):
    """Uma fala da conversa do ticket.

    `envio` fica nulo nas mensagens que chegaram de fora: elas não têm entrega
    para acompanhar.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    autor: AutorMensagem
    texto: str
    criado_em: datetime
    envio: EnvioDaMensagem | None


class NovaMensagem(BaseModel):
    """Resposta que o atendente envia pelo detalhe.

    A chave é gerada pela tela e identifica o envio: repetir a chave devolve a
    mensagem que já está gravada, em vez de mandar a mesma resposta duas vezes.
    """

    model_config = ConfigDict(extra="forbid")

    texto: TextoDaMensagem
    chave: UUID


class TicketDetalhado(BaseModel):
    """Detalhe do ticket, com a mensagem inteira e a classificação vigente.

    `classificacao` fica nula enquanto o ticket não tem nenhuma, e a resposta
    sugerida dentro dela fica nula quando a classificação não trouxe resposta.
    `email` fica nulo no Telegram, onde o cliente não informa endereço.

    `mensagem` continua sendo o texto que a IA classifica, e `conversa` traz as
    falas em ordem. No formulário a conversa tem só a mensagem que criou o
    ticket.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    email: str | None
    mensagem: str
    canal: CanalTicket
    status: StatusTicket
    criado_em: datetime
    resolvido_em: datetime | None
    classificacao: ClassificacaoVigente | None
    conversa: list[MensagemDaConversa]


class ContagensDoPainel(BaseModel):
    """Quantos tickets há em cada visão do menu.

    `revisao_manual` conta só os abertos nesse status, porque é assim que a
    visão correspondente recorta a lista. Um ticket resolvido que estava em
    revisão manual entra apenas em `resolvidos`.
    """

    model_config = ConfigDict(from_attributes=True)

    abertos: int
    revisao_manual: int
    resolvidos: int


class TempoAteResolver(BaseModel):
    mediana_segundos: int | None
    tickets: int


class VolumePorCategoria(BaseModel):
    categoria: Categoria
    tickets: int


class VolumePorPrioridade(BaseModel):
    prioridade: Prioridade
    tickets: int


class CorrigidosPelaEquipe(BaseModel):
    tickets: int
    classificados_pela_ia: int


class IndicadoresDoPainel(BaseModel):
    """Corpo de `GET /api/indicadores`, como `docs/INDICADORES.md` define."""

    periodo_dias: Literal[7, 30, 90]
    fuso: Literal["America/Fortaleza"]
    inicio: datetime
    fim: datetime
    tickets_no_periodo: int
    tempo_ate_resolver: TempoAteResolver
    volume_por_categoria: list[VolumePorCategoria]
    volume_por_prioridade: list[VolumePorPrioridade]
    corrigidos_pela_equipe: CorrigidosPelaEquipe
    pendentes: int
    nao_classificados_pela_ia: int


TituloDeArtigo = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=TITULO_DE_ARTIGO_MAXIMO
    ),
    SemCaractereNulo,
]
ConteudoDeArtigo = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=CONTEUDO_DE_ARTIGO_MAXIMO
    ),
    SemCaractereNulo,
]


class ArtigoEnviado(BaseModel):
    """Artigo criado ou editado pelo painel.

    A categoria é opcional porque uma regra pode valer para mais de uma: o prazo
    de reembolso aparece em financeiro e em cancelamento. `ativo` fica de fora
    porque ativar e desativar são ações próprias, e não uma edição do texto.
    """

    model_config = ConfigDict(extra="forbid")

    titulo: TituloDeArtigo
    conteudo: ConteudoDeArtigo
    categoria: Categoria | None = None


class ArtigoDoPainel(BaseModel):
    """Um artigo como a tela da base de conhecimento o mostra.

    `chave` identifica as regras que vieram do arquivo versionado e fica nula nos
    artigos escritos pelo painel. Ela aparece aqui para a tela poder avisar que
    uma regra é das iniciais, que a carga volta a reconhecer.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    chave: str | None
    titulo: str
    conteudo: str
    categoria: Categoria | None
    ativo: bool
    criado_em: datetime
    atualizado_em: datetime


class Ambiente(BaseModel):
    """O que a tela precisa saber antes de desenhar qualquer coisa.

    Só um campo, e aberto sem sessão de propósito: a tela de entrada e o
    formulário público também precisam avisar que são uma demonstração, e as
    duas aparecem antes de existir sessão. Não entra no corpo de
    `GET /api/sessao` porque aquele corpo está fixado campo a campo no contrato
    e a T33 já o consumiu.
    """

    demonstracao: bool
