"""Listagem do painel: recorte de resolução, filtros combinados e apresentação."""

from datetime import UTC, datetime, timedelta

import pytest

from app.api.consultas import RESUMO_MAXIMO
from app.db.modelos import Classificacao, Ticket
from app.formatos import Categoria, OrigemClassificacao, Prioridade, StatusTicket

BASE = datetime(2026, 12, 1, 12, tzinfo=UTC)


@pytest.fixture
def criar(sessao):
    """Grava um ticket com a classificação pedida e devolve o ticket."""

    def gravar(
        *,
        nome: str = "Ana Souza",
        mensagem: str = "Minha fatura veio com valor errado.",
        status: StatusTicket = StatusTicket.PENDENTE,
        minutos: int = 0,
        resolvido: bool = False,
        categoria: Categoria | None = None,
        prioridade: Prioridade | None = None,
        assunto: str | None = None,
        origem: OrigemClassificacao = OrigemClassificacao.IA,
    ) -> Ticket:
        criado_em = BASE + timedelta(minutes=minutos)
        ticket = Ticket(
            nome=nome,
            email="ana@exemplo.com",
            mensagem=mensagem,
            status=status,
            criado_em=criado_em,
            proxima_tentativa_em=criado_em,
            resolvido_em=criado_em if resolvido else None,
        )
        sessao.add(ticket)
        sessao.flush()

        if categoria is not None:
            sessao.add(
                Classificacao(
                    ticket_id=ticket.id,
                    origem=origem,
                    categoria=categoria,
                    prioridade=prioridade or Prioridade.BAIXA,
                    assunto=assunto or "Cobrança indevida",
                    resposta_sugerida="Vamos verificar a cobrança.",
                )
            )
            sessao.flush()

        return ticket

    return gravar


def listar(app_da_api, pedir, **filtros) -> list[dict]:
    resposta = pedir(app_da_api, "/api/tickets", params=filtros)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def ids(tickets: list[dict]) -> list[int]:
    return [ticket["id"] for ticket in tickets]


def test_sem_tickets_a_lista_vem_vazia(app_da_api, pedir):
    assert listar(app_da_api, pedir) == []


def test_o_padrao_mostra_so_os_abertos(app_da_api, pedir, criar):
    aberto = criar()
    criar(
        status=StatusTicket.CLASSIFICADO,
        resolvido=True,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
    )

    assert ids(listar(app_da_api, pedir)) == [aberto.id]


def test_recorte_de_resolucao(app_da_api, pedir, criar):
    aberto = criar()
    resolvido = criar(
        status=StatusTicket.CLASSIFICADO,
        resolvido=True,
        minutos=1,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
    )

    assert ids(listar(app_da_api, pedir, resolucao="abertos")) == [aberto.id]
    assert ids(listar(app_da_api, pedir, resolucao="resolvidos")) == [resolvido.id]
    assert ids(listar(app_da_api, pedir, resolucao="todos")) == [
        resolvido.id,
        aberto.id,
    ]


def test_aberto_e_o_ticket_sem_data_de_resolucao(app_da_api, pedir, criar):
    """Resolução e status de triagem são campos separados."""
    classificado = criar(
        status=StatusTicket.CLASSIFICADO,
        categoria=Categoria.OUTROS,
        prioridade=Prioridade.BAIXA,
    )

    aberto = listar(app_da_api, pedir)
    assert ids(aberto) == [classificado.id]
    assert aberto[0]["resolvido_em"] is None


def test_os_mais_recentes_vem_primeiro(app_da_api, pedir, criar):
    antigo = criar(minutos=0)
    recente = criar(minutos=10)
    do_meio = criar(minutos=5)

    assert ids(listar(app_da_api, pedir)) == [recente.id, do_meio.id, antigo.id]


def test_tickets_do_mesmo_instante_mantem_ordem_estavel(app_da_api, pedir, criar):
    primeiro = criar(minutos=0)
    segundo = criar(minutos=0)

    assert ids(listar(app_da_api, pedir)) == [segundo.id, primeiro.id]


def test_mostra_a_classificacao_vigente(app_da_api, pedir, criar, sessao):
    ticket = criar(
        status=StatusTicket.CLASSIFICADO,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
        assunto="Cobrança em duplicidade",
    )
    # A correção manual entra como um registro novo e passa a valer.
    sessao.add(
        Classificacao(
            ticket_id=ticket.id,
            origem=OrigemClassificacao.MANUAL,
            categoria=Categoria.CANCELAMENTO,
            prioridade=Prioridade.MEDIA,
            assunto="Pedido de cancelamento",
            resposta_sugerida=None,
        )
    )
    sessao.flush()

    (linha,) = listar(app_da_api, pedir)
    assert linha["categoria"] == Categoria.CANCELAMENTO
    assert linha["prioridade"] == Prioridade.MEDIA
    assert linha["assunto"] == "Pedido de cancelamento"


def test_uma_linha_por_ticket_mesmo_com_varias_classificacoes(
    app_da_api, pedir, criar, sessao
):
    ticket = criar(
        status=StatusTicket.CLASSIFICADO,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
    )
    for _ in range(2):
        sessao.add(
            Classificacao(
                ticket_id=ticket.id,
                origem=OrigemClassificacao.MANUAL,
                categoria=Categoria.OUTROS,
                prioridade=Prioridade.BAIXA,
                assunto="Dúvida",
                resposta_sugerida=None,
            )
        )
    sessao.flush()

    assert ids(listar(app_da_api, pedir)) == [ticket.id]


def test_ticket_sem_classificacao_vem_com_campos_nulos(app_da_api, pedir, criar):
    criar(nome="Bruno Lima", mensagem="O site não abre.")

    (linha,) = listar(app_da_api, pedir)
    assert linha["nome"] == "Bruno Lima"
    assert linha["status"] == StatusTicket.PENDENTE
    assert linha["categoria"] is None
    assert linha["prioridade"] is None
    assert linha["assunto"] is None
    assert linha["resumo"] == "O site não abre."


def test_o_resumo_cabe_em_uma_linha(app_da_api, pedir, criar):
    """Sem assunto, a tabela mostra o começo da mensagem, não a mensagem inteira."""
    criar(mensagem="Primeira linha\n\n  Segunda linha  ")

    (linha,) = listar(app_da_api, pedir)
    assert linha["resumo"] == "Primeira linha Segunda linha"


def test_o_resumo_corta_mensagem_longa_com_reticencias(app_da_api, pedir, criar):
    criar(mensagem="m" * (RESUMO_MAXIMO + 50))

    (linha,) = listar(app_da_api, pedir)
    assert linha["resumo"] == "m" * RESUMO_MAXIMO + "…"


def test_o_resumo_reduz_os_espacos_antes_de_cortar(app_da_api, pedir, criar):
    """Cortar antes de reduzir esconderia o pedido inteiro sem avisar do corte."""
    criar(mensagem="Oi" + " " * 170 + "meu acesso foi bloqueado")

    (linha,) = listar(app_da_api, pedir)
    assert linha["resumo"] == "Oi meu acesso foi bloqueado"


def test_o_resumo_corta_depois_de_reduzir_os_espacos(app_da_api, pedir, criar):
    """O corte conta o texto em uma linha, não os espaços que sumiram."""
    palavras = " ".join(["palavra"] * 40)
    criar(mensagem=f"\n\n  {palavras}  \n")

    (linha,) = listar(app_da_api, pedir)
    esperado = palavras[:RESUMO_MAXIMO].rstrip()
    assert len(palavras) > RESUMO_MAXIMO
    assert linha["resumo"] == f"{esperado}…"


@pytest.mark.parametrize("status", [StatusTicket.PENDENTE, StatusTicket.REVISAO_MANUAL])
def test_filtro_de_status_de_triagem(app_da_api, pedir, criar, status):
    criar(status=StatusTicket.PENDENTE, minutos=0)
    criar(status=StatusTicket.REVISAO_MANUAL, minutos=1)

    (linha,) = listar(app_da_api, pedir, status=status)
    assert linha["status"] == status


def test_filtro_de_categoria_e_de_prioridade(app_da_api, pedir, criar):
    financeiro = criar(
        status=StatusTicket.CLASSIFICADO,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
    )
    tecnico = criar(
        status=StatusTicket.CLASSIFICADO,
        minutos=1,
        categoria=Categoria.PROBLEMA_TECNICO,
        prioridade=Prioridade.BAIXA,
    )

    assert ids(listar(app_da_api, pedir, categoria="financeiro")) == [financeiro.id]
    assert ids(listar(app_da_api, pedir, prioridade="baixa")) == [tecnico.id]


def test_categoria_e_prioridade_deixam_de_fora_quem_nao_tem_classificacao(
    app_da_api, pedir, criar
):
    criar(minutos=5)
    classificado = criar(
        status=StatusTicket.CLASSIFICADO,
        categoria=Categoria.ACESSO_CONTA,
        prioridade=Prioridade.ALTA,
    )

    assert ids(listar(app_da_api, pedir, categoria="acesso_conta")) == [classificado.id]
    assert ids(listar(app_da_api, pedir, prioridade="alta")) == [classificado.id]


def test_os_filtros_se_combinam(app_da_api, pedir, criar):
    procurado = criar(
        status=StatusTicket.CLASSIFICADO,
        resolvido=True,
        minutos=0,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
    )
    # Cada um dos demais difere do procurado em exatamente um filtro.
    criar(
        status=StatusTicket.CLASSIFICADO,
        minutos=1,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
    )
    criar(
        status=StatusTicket.CLASSIFICADO,
        resolvido=True,
        minutos=2,
        categoria=Categoria.CANCELAMENTO,
        prioridade=Prioridade.ALTA,
    )
    criar(
        status=StatusTicket.CLASSIFICADO,
        resolvido=True,
        minutos=3,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.BAIXA,
    )

    combinados = listar(
        app_da_api,
        pedir,
        resolucao="resolvidos",
        status="classificado",
        categoria="financeiro",
        prioridade="alta",
    )

    assert ids(combinados) == [procurado.id]


def test_atalho_de_revisao_manual_combina_com_a_resolucao(app_da_api, pedir, criar):
    revisao = criar(status=StatusTicket.REVISAO_MANUAL, minutos=0)
    criar(status=StatusTicket.PENDENTE, minutos=1)

    assert ids(listar(app_da_api, pedir, status="revisao_manual")) == [revisao.id]


@pytest.mark.parametrize(
    ("filtro", "valor"),
    [
        ("resolucao", "abertas"),
        ("status", "arquivado"),
        ("categoria", "suporte"),
        ("prioridade", "urgente"),
    ],
)
def test_valor_desconhecido_de_filtro_e_recusado(app_da_api, pedir, filtro, valor):
    resposta = pedir(app_da_api, "/api/tickets", params={filtro: valor})

    assert resposta.status_code == 422
    assert resposta.json()["erros"] == [
        {"campo": filtro, "mensagem": "Confira este campo."}
    ]


def test_filtro_desconhecido_e_recusado(app_da_api, pedir):
    """Um nome de filtro errado não pode passar como lista sem recorte."""
    resposta = pedir(app_da_api, "/api/tickets", params={"prioridadee": "alta"})

    assert resposta.status_code == 422
    assert resposta.json()["erros"] == [
        {"campo": "prioridadee", "mensagem": "Campo não esperado neste envio."}
    ]
