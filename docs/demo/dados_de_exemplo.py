"""Cria os tickets fictícios que aparecem nos prints do README.

Rode com a API no ar e o banco migrado:

    python docs/demo/dados_de_exemplo.py --api http://127.0.0.1:8000

Cada ticket do formulário nasce pela rota pública `POST /api/tickets`, como se
tivesse vindo da tela. A classificação e o status entram depois, direto no
banco, com o mesmo formato que o worker grava: é o que deixa os prints mostrarem
todas as categorias, todas as prioridades e os estados da triagem sem depender
de uma rodada real da IA.

Os tickets do Telegram não passam pela rota pública, que é só do formulário:
eles entram direto no banco, no mesmo formato que o processo do Telegram grava,
com a conversa e o estado de entrega de cada mensagem.

A base de conhecimento entra junto, com as mesmas regras de
`app/conhecimento/regras_iniciais.json` que uma instalação carrega. As
classificações marcadas com regras recebem a cópia histórica do título e do
texto, como o worker grava, para o print do detalhe mostrar o bloco
"Baseada em". A regra que aparece no print é a do arquivo versionado: nada aqui
é escrito à mão só para a imagem.

O script não apaga nada e não serve para o banco de produção: use um banco de
demonstração. As pessoas, os endereços e as mensagens são inventados.
"""

import argparse
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from sqlalchemy import select as sa_select

from app.conhecimento.regras import carregar_regras, ler_regras
from app.db.conexao import criar_engine
from app.db.modelos import (
    Artigo,
    ArtigoDaClassificacao,
    Classificacao,
    Mensagem,
    Ticket,
)
from app.formatos import (
    AutorMensagem,
    CanalTicket,
    Categoria,
    EstadoDeEnvio,
    OrigemClassificacao,
    Prioridade,
    StatusTicket,
)

MODELO_DA_DEMO = "gemini-3.5-flash-lite"
VERSAO_DO_PROMPT = "2"

# A regra que o script deixa desativada, para o print da base mostrar
# uma regra fora de circulação ao lado das que a IA ainda recebe.
REGRA_DESATIVADA = "pausa-da-assinatura"


@dataclass(frozen=True)
class TicketDeExemplo:
    """Um ticket da demonstração, do envio ao estado em que o print o mostra."""

    nome: str
    email: str
    mensagem: str
    # Quanto tempo atrás o ticket chegou, para a lista ter datas variadas.
    horas_atras: float
    status: StatusTicket = StatusTicket.CLASSIFICADO
    categoria: Categoria | None = None
    prioridade: Prioridade | None = None
    assunto: str | None = None
    resposta_sugerida: str | None = None
    origem: OrigemClassificacao = OrigemClassificacao.IA
    resolvido: bool = False
    # Chaves das regras da base que sustentaram a resposta sugerida, na ordem em
    # que o bloco "Baseada em" as mostra. Vazio quando a sugestão não veio de
    # regra nenhuma, que é o outro caso que o detalhe precisa saber mostrar.
    regras: tuple[str, ...] = ()
    # Classificações anteriores do mesmo ticket, para mostrar uma correção
    # humana por cima do que a IA tinha proposto.
    anteriores: tuple[dict, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class FalaDeExemplo:
    """Uma mensagem da conversa, com quantos minutos depois da anterior ela veio."""

    autor: AutorMensagem
    texto: str
    # A primeira fala usa zero: é ela que cria o ticket, na hora da chegada.
    minutos: float = 2


@dataclass(frozen=True)
class ConversaDeExemplo:
    """Um ticket que chegou pelo Telegram, com a conversa inteira.

    Todas as mensagens que saem aparecem como entregues: os prints mostram o
    caminho comum, não o estado de exceção.
    """

    nome: str
    chat_id: int
    horas_atras: float
    falas: tuple[FalaDeExemplo, ...]
    categoria: Categoria
    prioridade: Prioridade
    assunto: str
    resposta_sugerida: str | None = None
    status: StatusTicket = StatusTicket.CLASSIFICADO
    resolvido: bool = False
    regras: tuple[str, ...] = ()


EXEMPLOS = (
    TicketDeExemplo(
        nome="Marina Rocha",
        email="marina@exemplo.com",
        mensagem=(
            "Cobraram a mensalidade duas vezes hoje. As duas compras já aparecem "
            "como confirmadas no cartão e preciso do estorno de uma delas."
        ),
        horas_atras=1.5,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
        assunto="Cobrança em duplicidade",
        regras=("cobranca-duplicada", "comprovante-e-nota-fiscal"),
        resposta_sugerida=(
            "Olá, Marina. Sentimos pelo transtorno. Para conferir as duas "
            "cobranças no seu cadastro, confirme a data e os quatro últimos "
            "dígitos do cartão. Com esses dados verificamos o que foi "
            "registrado e seguimos com o pedido de estorno da cobrança extra."
        ),
    ),
    TicketDeExemplo(
        nome="Diego Monteiro",
        email="diego@exemplo.com",
        mensagem=(
            "meu pix foi pago sabado e ta como pendente ate agr. na area de "
            "cursos manda assinar de novo"
        ),
        horas_atras=3,
        categoria=Categoria.FINANCEIRO,
        # Pago e sem acesso aos cursos: é cliente sem acesso, não só um aviso.
        prioridade=Prioridade.ALTA,
        assunto="Pix pago aparece como pendente",
        resposta_sugerida=(
            "Olá, Diego. Vamos conferir a compensação do Pix pago no sábado. "
            "Enquanto isso, não faça uma nova assinatura para não gerar cobrança "
            "duplicada."
        ),
    ),
    TicketDeExemplo(
        nome="Sofia Nakamura",
        email="sofia.nakamura@exemplo.com",
        mensagem="Aceitam boleto no plano trimestral?",
        horas_atras=26,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.BAIXA,
        assunto="Formas de pagamento do plano trimestral",
        regras=("formas-de-pagamento",),
        resposta_sugerida=(
            "Olá, Sofia. O plano trimestral aceita cartão e Pix. Podemos avisar "
            "você caso o boleto passe a ser aceito."
        ),
    ),
    TicketDeExemplo(
        nome="Rafael Tavares",
        email="rafael.tavares@exemplo.com",
        mensagem=(
            "n consigo loga, fica pedindo codigo e o email n chega. ja olhei o "
            "spam e nada"
        ),
        horas_atras=2,
        categoria=Categoria.ACESSO_CONTA,
        prioridade=Prioridade.ALTA,
        assunto="Código de acesso não chega por e-mail",
        resposta_sugerida=(
            "Olá, Rafael. Vamos verificar o envio do código para o seu endereço "
            "e conferir se há bloqueio na fila de e-mails. Enquanto isso, "
            "confirme se o endereço do cadastro é o mesmo que você usa para "
            "entrar."
        ),
    ),
    TicketDeExemplo(
        nome="Camila Prado",
        email="camila.prado@exemplo.com",
        mensagem=(
            "Posso mudar o e-mail do cadastro sem perder meu progresso? Ainda "
            "tenho acesso aos dois endereços."
        ),
        horas_atras=30,
        categoria=Categoria.ACESSO_CONTA,
        prioridade=Prioridade.BAIXA,
        assunto="Troca de e-mail sem perder o progresso",
        resposta_sugerida=(
            "Olá, Camila. A troca de endereço mantém o histórico de aulas "
            "concluídas. Confirme o novo endereço nesta conversa que seguimos "
            "com a alteração."
        ),
    ),
    TicketDeExemplo(
        nome="Henrique Lemos",
        email="henrique.lemos@exemplo.com",
        mensagem=(
            "Quero cancelar a assinatura antes da próxima renovação. Consigo "
            "fazer isso pelo celular?"
        ),
        horas_atras=5,
        categoria=Categoria.CANCELAMENTO,
        prioridade=Prioridade.MEDIA,
        assunto="Cancelamento antes da renovação",
        regras=("cancelamento-da-assinatura", "reembolso-de-assinatura"),
        resposta_sugerida=(
            "Olá, Henrique. O cancelamento pode ser pedido pelo celular, na área "
            "de assinatura. Confirme a data da sua próxima renovação para "
            "acompanharmos o pedido."
        ),
    ),
    TicketDeExemplo(
        nome="Patrícia Guedes",
        email="patricia.guedes@exemplo.com",
        mensagem=(
            "Parei de estudar e queria remover o cartão do cadastro. Se eu só "
            "excluir o cartão, o plano vai renovar mesmo assim?"
        ),
        horas_atras=49,
        categoria=Categoria.CANCELAMENTO,
        prioridade=Prioridade.BAIXA,
        assunto="Dúvida sobre remover o cartão e a renovação",
        resposta_sugerida=(
            "Olá, Patrícia. Retirar o cartão não encerra o plano: a renovação "
            "continua programada até o cancelamento ser pedido. Se quiser "
            "encerrar, podemos registrar o pedido."
        ),
    ),
    TicketDeExemplo(
        nome="Bruno Carvalho",
        email="bruno.carvalho@exemplo.com",
        mensagem=(
            "Desde ontem nenhuma aula carrega no tablet. No celular só aparece "
            "uma tela branca depois que clico em reproduzir. Reiniciei os "
            "aparelhos, testei duas redes e baixei novamente o aplicativo."
        ),
        horas_atras=4,
        categoria=Categoria.PROBLEMA_TECNICO,
        prioridade=Prioridade.ALTA,
        assunto="Aulas não carregam em nenhum aparelho",
        regras=("problema-tecnico-no-video",),
        resposta_sugerida=(
            "Olá, Bruno. Vamos conferir o player nos dois aparelhos e verificar "
            "se há indisponibilidade em andamento. Informe o modelo do tablet "
            "para reproduzirmos o problema."
        ),
    ),
    TicketDeExemplo(
        nome="Letícia Moura",
        email="leticia.moura@exemplo.com",
        mensagem=(
            "A aula abre normalmente, só que a legenda em português está uns dez "
            "segundos adiantada no segundo módulo."
        ),
        horas_atras=27,
        categoria=Categoria.PROBLEMA_TECNICO,
        prioridade=Prioridade.MEDIA,
        assunto="Legenda fora de sincronia no módulo 2",
        resposta_sugerida=(
            "Olá, Letícia. Vamos verificar a sincronia da legenda do segundo "
            "módulo. A aula continua disponível enquanto isso."
        ),
    ),
    TicketDeExemplo(
        nome="Otávio Ferraz",
        email="otavio.ferraz@exemplo.com",
        mensagem=(
            "Tem como sugerir um curso de planilhas para quem trabalha em "
            "estoque? Seria útil ter exemplos de inventário."
        ),
        horas_atras=52,
        categoria=Categoria.OUTROS,
        prioridade=Prioridade.BAIXA,
        assunto="Sugestão de curso de planilhas",
        resposta_sugerida=(
            "Olá, Otávio. Obrigado pela sugestão: vamos registrá-la para a "
            "equipe de conteúdo avaliar."
        ),
    ),
    TicketDeExemplo(
        nome="Juliana Peixoto",
        email="juliana.peixoto@exemplo.com",
        mensagem="Não consigo avançar.",
        horas_atras=6,
        status=StatusTicket.REVISAO_MANUAL,
    ),
    TicketDeExemplo(
        nome="Wesley Antunes",
        email="wesley.antunes@exemplo.com",
        mensagem=(
            "Oi! Comprei pela promoção de novembro, troquei de plano em "
            "dezembro, pedi ajuda no chat, me pediram para abrir um chamado, "
            "abri, e agora estou sem saber se o combinado valeu. Podem olhar o "
            "histórico e me dizer em que pé está?"
        ),
        horas_atras=28,
        status=StatusTicket.REVISAO_MANUAL,
    ),
    TicketDeExemplo(
        nome="Fernanda Dias",
        email="fernanda.dias@exemplo.com",
        mensagem=(
            "Não reconheço a assinatura que apareceu na fatura. Nunca contratei "
            "um plano anual e quero contestar esse débito."
        ),
        horas_atras=74,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
        assunto="Contestação de assinatura não reconhecida",
        resposta_sugerida=(
            "Olá, Fernanda. Para registrar a contestação, confirme a data e o "
            "valor que aparecem na fatura. Se quiser, podemos tratar a próxima "
            "renovação enquanto o caso é analisado."
        ),
        resolvido=True,
    ),
    TicketDeExemplo(
        nome="Gustavo Sampaio",
        email="gustavo.sampaio@exemplo.com",
        mensagem=(
            "Senha nova tb n funciona. Troquei pelo link q vcs mandaram, mas qdo "
            "tento entrar diz q minha conta foi bloqueada por tentativas demais."
        ),
        horas_atras=78,
        categoria=Categoria.ACESSO_CONTA,
        prioridade=Prioridade.ALTA,
        assunto="Conta bloqueada por tentativas de acesso",
        # Sem regras de propósito: a correção manual reescreveu a sugestão, e um
        # texto novo não veio daquelas regras. Só a correção que conserva a
        # resposta palavra por palavra herda a procedência.
        resposta_sugerida=(
            "Olá, Gustavo. O bloqueio por tentativas é temporário. Confirme o "
            "e-mail do cadastro para verificarmos o estado da conta e "
            "orientarmos a próxima tentativa de acesso."
        ),
        # A IA tinha proposto outra leitura; a correção manual é a que vale.
        origem=OrigemClassificacao.MANUAL,
        anteriores=(
            {
                "categoria": Categoria.PROBLEMA_TECNICO,
                "prioridade": Prioridade.MEDIA,
                "assunto": "Falha ao entrar depois de trocar a senha",
                "resposta_sugerida": (
                    "Olá, Gustavo. Vamos verificar a tela de login do aplicativo."
                ),
            },
        ),
        resolvido=True,
    ),
    TicketDeExemplo(
        nome="Aline Barros",
        email="aline.barros@exemplo.com",
        mensagem=(
            "A cobrança não passou, vou perder o acesso hoje? O painel diz que o "
            "plano só vence amanhã e por enquanto consigo assistir."
        ),
        horas_atras=0.2,
        status=StatusTicket.PENDENTE,
    ),
)


CONVERSAS = (
    ConversaDeExemplo(
        nome="Mariana Lopes",
        chat_id=81720114,
        horas_atras=0.6,
        falas=(
            FalaDeExemplo(
                AutorMensagem.CLIENTE,
                "Fui cobrada duas vezes da mensalidade deste mês.",
                minutos=0,
            ),
            FalaDeExemplo(
                AutorMensagem.SISTEMA,
                "Recebemos sua mensagem. Nossa equipe vai acompanhar seu "
                "atendimento.",
                minutos=0,
            ),
            FalaDeExemplo(
                AutorMensagem.ATENDENTE,
                "Olá, Mariana! Já localizamos a segunda cobrança e pedimos o "
                "estorno. O valor volta ao cartão em até cinco dias úteis.",
                minutos=6,
            ),
            FalaDeExemplo(
                AutorMensagem.CLIENTE, "Obrigada! Vou acompanhar por aqui.", minutos=3
            ),
        ),
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
        assunto="Cobrança em duplicidade",
        regras=("cobranca-duplicada", "telegram-aceita-so-texto"),
        resposta_sugerida=(
            "Olá, Mariana. Localizamos duas cobranças da mensalidade deste mês e "
            "vamos pedir o estorno da segunda."
        ),
    ),
    ConversaDeExemplo(
        nome="Otávio Brandão",
        chat_id=81720388,
        horas_atras=2.2,
        falas=(
            FalaDeExemplo(
                AutorMensagem.CLIENTE,
                "o app trava toda vez que abro a aula 4, ja tentei desinstalar",
                minutos=0,
            ),
            FalaDeExemplo(
                AutorMensagem.SISTEMA,
                "Recebemos sua mensagem. Nossa equipe vai acompanhar seu "
                "atendimento.",
                minutos=0,
            ),
        ),
        categoria=Categoria.PROBLEMA_TECNICO,
        prioridade=Prioridade.MEDIA,
        assunto="App trava na aula 4",
        resposta_sugerida=(
            "Olá, Otávio. Vamos reproduzir a aula 4 no mesmo aparelho que você "
            "usa. Enquanto isso, ela também abre pelo navegador."
        ),
    ),
    ConversaDeExemplo(
        nome="Rita Camargo",
        chat_id=81720502,
        horas_atras=5.5,
        falas=(
            FalaDeExemplo(
                AutorMensagem.CLIENTE,
                "Quero cancelar a assinatura deste mês.",
                minutos=0,
            ),
            FalaDeExemplo(
                AutorMensagem.SISTEMA,
                "Recebemos sua mensagem. Nossa equipe vai acompanhar seu "
                "atendimento.",
                minutos=0,
            ),
            FalaDeExemplo(
                AutorMensagem.ATENDENTE,
                "Olá, Rita. O cancelamento está registrado e não haverá nova "
                "cobrança. Seu acesso continua até o fim do período já pago.",
                minutos=9,
            ),
        ),
        categoria=Categoria.CANCELAMENTO,
        prioridade=Prioridade.MEDIA,
        assunto="Pedido de cancelamento",
        resposta_sugerida=(
            "Olá, Rita. Registramos o cancelamento e o acesso continua até o fim "
            "do período já pago."
        ),
        resolvido=True,
    ),
)


def _enviar(api: str, exemplo: TicketDeExemplo) -> int:
    """Cria o ticket pela rota pública e devolve o id que a API confirmou."""
    corpo = json.dumps(
        {
            "nome": exemplo.nome,
            "email": exemplo.email,
            "mensagem": exemplo.mensagem,
        }
    ).encode("utf-8")
    pedido = Request(
        f"{api.rstrip('/')}/api/tickets",
        data=corpo,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(pedido, timeout=10) as resposta:
            return json.load(resposta)["id"]
    except HTTPError as erro:
        detalhe = erro.read().decode("utf-8", "replace")
        raise SystemExit(
            f"A API recusou o ticket de {exemplo.nome}: {erro.code} {detalhe}"
        ) from erro


def _regras_por_chave(sessao) -> dict[str, Artigo]:
    """As regras iniciais já carregadas, pela chave do arquivo versionado."""
    return {
        artigo.chave: artigo
        for artigo in sessao.scalars(sa_select(Artigo).where(Artigo.chave.is_not(None)))
    }


def _gravar_regras(sessao, classificacao_id: int, chaves, regras) -> None:
    """Liga as regras à classificação com a cópia do texto, como o worker faz.

    A cópia é do artigo como ele está agora, que é o que a IA teria lido nesta
    carga. Editar a regra pelo painel depois não muda mais esta linha, e é esse
    comportamento que o print do detalhe mostra.
    """
    for chave in chaves:
        artigo = regras[chave]
        sessao.add(
            ArtigoDaClassificacao(
                classificacao_id=classificacao_id,
                artigo_id=artigo.id,
                titulo=artigo.titulo,
                conteudo=artigo.conteudo,
            )
        )


def _classificar(sessao, ticket_id: int, exemplo: TicketDeExemplo, regras) -> None:
    """Grava as classificações do ticket, da mais antiga para a vigente.

    A vigente é a de maior id, como a API e o painel leem. Por isso a correção
    manual entra depois da proposta da IA, e não no lugar dela.
    """
    for anterior in exemplo.anteriores:
        sessao.add(
            Classificacao(
                ticket_id=ticket_id,
                origem=OrigemClassificacao.IA,
                modelo=MODELO_DA_DEMO,
                versao_prompt=VERSAO_DO_PROMPT,
                **anterior,
            )
        )
        sessao.flush()

    if exemplo.categoria is None:
        return

    da_ia = exemplo.origem is OrigemClassificacao.IA
    vigente = Classificacao(
        ticket_id=ticket_id,
        origem=exemplo.origem,
        categoria=exemplo.categoria,
        prioridade=exemplo.prioridade,
        assunto=exemplo.assunto,
        resposta_sugerida=exemplo.resposta_sugerida,
        modelo=MODELO_DA_DEMO if da_ia else None,
        versao_prompt=VERSAO_DO_PROMPT if da_ia else None,
    )
    sessao.add(vigente)
    sessao.flush()
    _gravar_regras(sessao, vigente.id, exemplo.regras, regras)


def _gravar_conversa(
    sessao, conversa: ConversaDeExemplo, agora: datetime, regras
) -> None:
    """Cria o ticket do Telegram e a conversa, como o processo do Telegram faz.

    `tickets.mensagem` recebe só as falas do cliente, que é o texto que a IA
    classifica. Os avisos e as respostas ficam apenas na conversa.
    """
    chegada = agora - timedelta(hours=conversa.horas_atras)
    do_cliente = [
        fala.texto for fala in conversa.falas if fala.autor is AutorMensagem.CLIENTE
    ]
    ticket = Ticket(
        nome=conversa.nome,
        email=None,
        mensagem="\n".join(do_cliente),
        canal=CanalTicket.TELEGRAM,
        telegram_chat_id=conversa.chat_id,
        status=conversa.status,
        criado_em=chegada,
        proxima_tentativa_em=chegada,
        tentativas=0 if conversa.status is StatusTicket.PENDENTE else 1,
    )
    sessao.add(ticket)
    sessao.flush()

    instante = chegada
    mensagem_no_telegram = conversa.chat_id % 1000
    for fala in conversa.falas:
        instante += timedelta(minutes=fala.minutos)
        mensagem_no_telegram += 1
        do_cliente_agora = fala.autor is AutorMensagem.CLIENTE
        sessao.add(
            Mensagem(
                ticket_id=ticket.id,
                autor=fala.autor,
                texto=fala.texto,
                criado_em=instante,
                telegram_chat_id=conversa.chat_id,
                telegram_message_id=mensagem_no_telegram,
                # O que chegou de fora não tem entrega a acompanhar; o que saiu
                # aparece entregue, que é o caminho comum.
                chave_envio=None if do_cliente_agora else uuid4(),
                envio_estado=None if do_cliente_agora else EstadoDeEnvio.ENVIADO,
            )
        )

    classificacao = Classificacao(
        ticket_id=ticket.id,
        origem=OrigemClassificacao.IA,
        categoria=conversa.categoria,
        prioridade=conversa.prioridade,
        assunto=conversa.assunto,
        resposta_sugerida=conversa.resposta_sugerida,
        modelo=MODELO_DA_DEMO,
        versao_prompt=VERSAO_DO_PROMPT,
    )
    sessao.add(classificacao)
    if conversa.resolvido:
        ticket.resolvido_em = instante + timedelta(minutes=5)
    sessao.flush()
    _gravar_regras(sessao, classificacao.id, conversa.regras, regras)


def povoar(api: str) -> int:
    """Envia os exemplos e deixa cada um no estado que o print mostra."""
    from sqlalchemy.orm import Session

    banco = criar_engine()
    criados = 0
    try:
        with Session(banco) as sessao, sessao.begin():
            agora = datetime.now(UTC)
            # As mesmas regras que uma instalação carrega. `carregar_regras` não
            # mexe no que já existe, então rodar o script de novo sobre um banco
            # de demonstração não desfaz edição feita pelo painel.
            carregar_regras(sessao, ler_regras())
            sessao.flush()
            regras = _regras_por_chave(sessao)
            # Uma regra fica desativada para o print da base mostrar os dois
            # estados. É o que o painel faz quando uma regra sai de circulação:
            # não existe exclusão, o texto continua na base e as classificações
            # antigas seguem apontando para ele.
            regras[REGRA_DESATIVADA].ativo = False
            for exemplo in EXEMPLOS:
                ticket_id = _enviar(api, exemplo)
                ticket = sessao.get(Ticket, ticket_id)
                ticket.criado_em = agora - timedelta(hours=exemplo.horas_atras)
                ticket.status = exemplo.status
                if exemplo.status is not StatusTicket.PENDENTE:
                    # Fora da fila: nenhuma tentativa pendente para o worker.
                    ticket.tentativas = 1
                _classificar(sessao, ticket_id, exemplo, regras)
                if exemplo.resolvido:
                    ticket.resolvido_em = ticket.criado_em + timedelta(hours=2)
                criados += 1
            for conversa in CONVERSAS:
                _gravar_conversa(sessao, conversa, agora, regras)
                criados += 1
    finally:
        banco.dispose()
    return criados


def principal() -> int:
    analisador = argparse.ArgumentParser(
        prog="python docs/demo/dados_de_exemplo.py",
        description="Cria os tickets fictícios usados nos prints do README.",
    )
    analisador.add_argument(
        "--api",
        default="http://127.0.0.1:8000",
        help="Endereço da API no ar (padrão: http://127.0.0.1:8000).",
    )
    opcoes = analisador.parse_args()

    criados = povoar(opcoes.api)
    print(f"{criados} tickets fictícios criados em {opcoes.api}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
