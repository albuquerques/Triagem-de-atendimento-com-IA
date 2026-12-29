"""Contrato dos indicadores da v1.3, inclusive limites e histórico da triagem."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app.api import indicadores
from app.db.modelos import Classificacao, Ticket
from app.formatos import Categoria, OrigemClassificacao, Prioridade, StatusTicket

FUSO = ZoneInfo("America/Fortaleza")
AGORA = datetime(2026, 12, 30, 2, 30, tzinfo=UTC)  # 29/12 às 23h30 em Fortaleza


def local(mes: int, dia: int, hora: int = 12, minuto: int = 0) -> datetime:
    return datetime(2026, mes, dia, hora, minuto, tzinfo=FUSO)


@pytest.fixture(autouse=True)
def fixar_agora(monkeypatch):
    monkeypatch.setattr(indicadores, "agora_do_banco", lambda _sessao: AGORA)


def criar(
    sessao,
    *,
    criado: datetime | None = None,
    status: StatusTicket = StatusTicket.PENDENTE,
    resolvido: datetime | None = None,
) -> Ticket:
    criado = criado or local(12, 29)
    ticket = Ticket(
        nome="Cliente fictício",
        email="cliente@example.test",
        mensagem="Mensagem fictícia",
        criado_em=criado,
        proxima_tentativa_em=criado,
        resolvido_em=resolvido,
        status=status,
    )
    sessao.add(ticket)
    sessao.flush()
    return ticket


def classificar(
    sessao,
    ticket: Ticket,
    origem: OrigemClassificacao,
    categoria: Categoria = Categoria.FINANCEIRO,
    prioridade: Prioridade = Prioridade.ALTA,
    resposta: str = "Resposta fictícia",
) -> None:
    sessao.add(
        Classificacao(
            ticket_id=ticket.id,
            origem=origem,
            categoria=categoria,
            prioridade=prioridade,
            assunto="Assunto fictício",
            resposta_sugerida=resposta,
        )
    )
    sessao.flush()


def consultar(app_da_api, pedir, periodo: int | None = None) -> dict:
    caminho = "/api/indicadores"
    if periodo is not None:
        caminho += f"?periodo={periodo}"
    resposta = pedir(app_da_api, caminho)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_periodo_vazio_devolve_corpo_completo_e_mediana_nula(app_da_api, pedir):
    assert consultar(app_da_api, pedir) == {
        "periodo_dias": 30,
        "fuso": "America/Fortaleza",
        "inicio": "2026-11-30T00:00:00-03:00",
        "fim": "2026-12-30T00:00:00-03:00",
        "tickets_no_periodo": 0,
        "tempo_ate_resolver": {"mediana_segundos": None, "tickets": 0},
        "volume_por_categoria": [
            {"categoria": categoria, "tickets": 0} for categoria in Categoria
        ],
        "volume_por_prioridade": [
            {"prioridade": prioridade, "tickets": 0}
            for prioridade in (
                Prioridade.ALTA,
                Prioridade.MEDIA,
                Prioridade.BAIXA,
            )
        ],
        "corrigidos_pela_equipe": {"tickets": 0, "classificados_pela_ia": 0},
        "pendentes": 0,
        "nao_classificados_pela_ia": 0,
    }


def test_periodo_de_90_dias_e_aceito(app_da_api, pedir):
    corpo = consultar(app_da_api, pedir, 90)
    assert corpo["periodo_dias"] == 90
    assert corpo["inicio"] == "2026-10-01T00:00:00-03:00"


@pytest.mark.parametrize("periodo", [0, 6, 8, 31, 91, "abc"])
def test_periodo_fora_das_tres_opcoes_responde_422(app_da_api, pedir, periodo):
    resposta = pedir(app_da_api, f"/api/indicadores?periodo={periodo}")
    assert resposta.status_code == 422


def test_periodo_inclui_hoje_e_respeita_meia_noite_de_fortaleza(
    app_da_api, pedir, sessao
):
    criar(sessao, criado=local(12, 22, 23, 59))  # fora dos 7 dias
    criar(sessao, criado=local(12, 23, 0))  # primeiro instante incluído
    criar(sessao, criado=local(12, 29, 22))  # hoje às 22h, já é 30/12 em UTC
    criar(sessao, criado=local(12, 30, 0))  # fim exclusivo

    corpo = consultar(app_da_api, pedir, 7)
    assert corpo["inicio"] == "2026-12-23T00:00:00-03:00"
    assert corpo["fim"] == "2026-12-30T00:00:00-03:00"
    assert corpo["tickets_no_periodo"] == 2
    assert corpo["pendentes"] == 2


def test_tempo_usa_ultima_resolucao_e_mediana_mesmo_para_ticket_antigo(
    app_da_api, pedir, sessao
):
    antigo = criar(
        sessao,
        criado=local(11, 1),
        status=StatusTicket.CLASSIFICADO,
        resolvido=local(12, 20),
    )
    antigo.resolvido_em = None  # reaberto; a resolução anterior deixa de contar
    antigo.resolvido_em = local(12, 29)
    novo = criar(
        sessao,
        criado=local(12, 29, 21),
        status=StatusTicket.CLASSIFICADO,
        resolvido=local(12, 29, 22),
    )
    outro = criar(
        sessao,
        criado=local(12, 29, 19),
        status=StatusTicket.CLASSIFICADO,
        resolvido=local(12, 29, 22),
    )
    sessao.flush()

    corpo = consultar(app_da_api, pedir, 30)
    duracao_nova = (novo.resolvido_em - novo.criado_em).total_seconds()
    duracao_mediana = (outro.resolvido_em - outro.criado_em).total_seconds()
    assert (antigo.resolvido_em - antigo.criado_em).total_seconds() > duracao_mediana
    assert duracao_nova < duracao_mediana
    assert corpo["tempo_ate_resolver"] == {
        "mediana_segundos": int(duracao_mediana),
        "tickets": 3,
    }
    assert corpo["tickets_no_periodo"] == 2  # criação e resolução têm recortes distintos


def test_compara_correcao_com_a_ultima_ia_e_volume_com_a_vigente(
    app_da_api, pedir, sessao
):
    ticket = criar(sessao, status=StatusTicket.CLASSIFICADO)
    classificar(sessao, ticket, OrigemClassificacao.IA)
    classificar(
        sessao, ticket, OrigemClassificacao.IA,
        Categoria.ACESSO_CONTA, Prioridade.MEDIA,
    )
    classificar(sessao, ticket, OrigemClassificacao.MANUAL)

    corpo = consultar(app_da_api, pedir)
    assert corpo["corrigidos_pela_equipe"] == {
        "tickets": 1, "classificados_pela_ia": 1,
    }
    assert corpo["volume_por_categoria"][0] == {
        "categoria": "financeiro", "tickets": 1,
    }
    assert corpo["volume_por_prioridade"][0] == {
        "prioridade": "alta", "tickets": 1,
    }


def test_varias_correcoes_contam_uma_vez_desfeita_e_so_resposta_nao_contam(
    app_da_api, pedir, sessao
):
    corrigido = criar(sessao, status=StatusTicket.CLASSIFICADO)
    classificar(sessao, corrigido, OrigemClassificacao.IA)
    classificar(sessao, corrigido, OrigemClassificacao.MANUAL, Categoria.OUTROS)
    classificar(sessao, corrigido, OrigemClassificacao.MANUAL, Categoria.CANCELAMENTO)

    desfeito = criar(sessao, status=StatusTicket.CLASSIFICADO)
    classificar(sessao, desfeito, OrigemClassificacao.IA)
    classificar(sessao, desfeito, OrigemClassificacao.MANUAL, Categoria.OUTROS)
    classificar(sessao, desfeito, OrigemClassificacao.MANUAL)

    so_resposta = criar(sessao, status=StatusTicket.CLASSIFICADO)
    classificar(sessao, so_resposta, OrigemClassificacao.IA)
    classificar(sessao, so_resposta, OrigemClassificacao.MANUAL, resposta="Reescrita")

    corpo = consultar(app_da_api, pedir)
    assert corpo["corrigidos_pela_equipe"] == {
        "tickets": 1, "classificados_pela_ia": 3,
    }
    assert corpo["volume_por_categoria"][0:2] == [
        {"categoria": "financeiro", "tickets": 2},
        {"categoria": "cancelamento", "tickets": 1},
    ]


def test_ia_falhou_manual_entra_no_volume_e_grupos_somam_total(
    app_da_api, pedir, sessao
):
    com_ia = criar(sessao, status=StatusTicket.PENDENTE)
    classificar(sessao, com_ia, OrigemClassificacao.IA)
    criar(sessao, status=StatusTicket.PENDENTE)
    manual = criar(sessao, status=StatusTicket.CLASSIFICADO)
    classificar(sessao, manual, OrigemClassificacao.MANUAL, Categoria.OUTROS)
    criar(sessao, status=StatusTicket.REVISAO_MANUAL)

    corpo = consultar(app_da_api, pedir)
    grupos = (
        corpo["corrigidos_pela_equipe"]["classificados_pela_ia"],
        corpo["pendentes"],
        corpo["nao_classificados_pela_ia"],
    )
    assert grupos == (1, 1, 2)
    assert sum(grupos) == corpo["tickets_no_periodo"] == 4
    assert sum(linha["tickets"] for linha in corpo["volume_por_categoria"]) == 2
    assert {linha["categoria"]: linha["tickets"] for linha in corpo["volume_por_categoria"]}[
        "outros"
    ] == 1


def test_volume_ordena_categorias_por_contagem_e_desempata_na_ordem_fixa(
    app_da_api, pedir, sessao
):
    for categoria, prioridade in (
        (Categoria.ACESSO_CONTA, Prioridade.MEDIA),
        (Categoria.FINANCEIRO, Prioridade.BAIXA),
        (Categoria.OUTROS, Prioridade.MEDIA),
        (Categoria.CANCELAMENTO, Prioridade.MEDIA),
        (Categoria.FINANCEIRO, Prioridade.BAIXA),
        (Categoria.ACESSO_CONTA, Prioridade.ALTA),
    ):
        ticket = criar(sessao, status=StatusTicket.CLASSIFICADO)
        classificar(sessao, ticket, OrigemClassificacao.MANUAL, categoria, prioridade)

    corpo = consultar(app_da_api, pedir)
    assert [linha["categoria"] for linha in corpo["volume_por_categoria"]] == [
        "financeiro", "acesso_conta", "cancelamento", "outros", "problema_tecnico"
    ]
    assert [linha["tickets"] for linha in corpo["volume_por_categoria"]] == [
        2, 2, 1, 1, 0
    ]
    assert corpo["volume_por_prioridade"] == [
        {"prioridade": "alta", "tickets": 1},
        {"prioridade": "media", "tickets": 3},
        {"prioridade": "baixa", "tickets": 2},
    ]
