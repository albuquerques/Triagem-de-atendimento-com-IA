"""Cria os tickets fictícios que aparecem nos prints do README.

Rode com a API no ar e o banco migrado:

    python docs/demo/dados_de_exemplo.py --api http://127.0.0.1:8000

Cada ticket nasce pela rota pública `POST /api/tickets`, como se tivesse vindo
do formulário. A classificação e o status entram depois, direto no banco, com o
mesmo formato que o worker grava: é o que deixa os prints mostrarem todas as
categorias, todas as prioridades e os estados da triagem sem depender de uma
rodada real da IA.

O script não apaga nada e não serve para o banco de produção: use um banco de
demonstração. As pessoas, os endereços e as mensagens são inventados.
"""

import argparse
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.db.conexao import criar_engine
from app.db.modelos import Classificacao, Ticket
from app.formatos import Categoria, OrigemClassificacao, Prioridade, StatusTicket

MODELO_DA_DEMO = "gemini-3.5-flash-lite"
VERSAO_DO_PROMPT = "2"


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
    # Classificações anteriores do mesmo ticket, para mostrar uma correção
    # humana por cima do que a IA tinha proposto.
    anteriores: tuple[dict, ...] = field(default_factory=tuple)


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


def _classificar(sessao, ticket_id: int, exemplo: TicketDeExemplo) -> None:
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
    sessao.add(
        Classificacao(
            ticket_id=ticket_id,
            origem=exemplo.origem,
            categoria=exemplo.categoria,
            prioridade=exemplo.prioridade,
            assunto=exemplo.assunto,
            resposta_sugerida=exemplo.resposta_sugerida,
            modelo=MODELO_DA_DEMO if da_ia else None,
            versao_prompt=VERSAO_DO_PROMPT if da_ia else None,
        )
    )
    sessao.flush()


def povoar(api: str) -> int:
    """Envia os exemplos e deixa cada um no estado que o print mostra."""
    from sqlalchemy.orm import Session

    banco = criar_engine()
    criados = 0
    try:
        with Session(banco) as sessao, sessao.begin():
            agora = datetime.now(UTC)
            for exemplo in EXEMPLOS:
                ticket_id = _enviar(api, exemplo)
                ticket = sessao.get(Ticket, ticket_id)
                ticket.criado_em = agora - timedelta(hours=exemplo.horas_atras)
                ticket.status = exemplo.status
                if exemplo.status is not StatusTicket.PENDENTE:
                    # Fora da fila: nenhuma tentativa pendente para o worker.
                    ticket.tentativas = 1
                _classificar(sessao, ticket_id, exemplo)
                if exemplo.resolvido:
                    ticket.resolvido_em = ticket.criado_em + timedelta(hours=2)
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
