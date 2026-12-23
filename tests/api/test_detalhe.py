"""Detalhe do ticket: leitura, classificação manual, resolução e reabertura."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import event, select

from app.api.esquemas import ASSUNTO_MAXIMO, RESPOSTA_MAXIMA
from app.db.modelos import Classificacao, Ticket
from app.formatos import Categoria, OrigemClassificacao, Prioridade, StatusTicket

BASE = datetime(2026, 12, 1, 12, tzinfo=UTC)

CLASSIFICACAO = {
    "categoria": "cancelamento",
    "prioridade": "media",
    "assunto": "Pedido de cancelamento",
    "resposta_sugerida": "Vamos cuidar do cancelamento hoje.",
}


@pytest.fixture
def criar(sessao):
    """Grava um ticket e, se pedido, uma classificação, e devolve o ticket."""

    def gravar(
        *,
        nome: str = "Ana Souza",
        email: str = "ana@exemplo.com",
        mensagem: str = "Minha fatura veio com valor errado.",
        status: StatusTicket = StatusTicket.PENDENTE,
        resolvido: bool = False,
        categoria: Categoria | None = None,
        prioridade: Prioridade = Prioridade.ALTA,
        assunto: str = "Cobrança indevida",
        resposta_sugerida: str | None = "Vamos verificar a cobrança.",
        origem: OrigemClassificacao = OrigemClassificacao.IA,
    ) -> Ticket:
        ticket = Ticket(
            nome=nome,
            email=email,
            mensagem=mensagem,
            status=status,
            criado_em=BASE,
            proxima_tentativa_em=BASE,
            resolvido_em=BASE if resolvido else None,
        )
        sessao.add(ticket)
        sessao.flush()

        if categoria is not None:
            sessao.add(
                Classificacao(
                    ticket_id=ticket.id,
                    origem=origem,
                    categoria=categoria,
                    prioridade=prioridade,
                    assunto=assunto,
                    resposta_sugerida=resposta_sugerida,
                )
            )
            sessao.flush()

        return ticket

    return gravar


@pytest.fixture
def classificado(criar):
    """Ticket já classificado pela IA, o estado que permite resolver."""
    return criar(
        status=StatusTicket.CLASSIFICADO,
        categoria=Categoria.FINANCEIRO,
        prioridade=Prioridade.ALTA,
        assunto="Cobrança em duplicidade",
    )


def detalhe(app_da_api, pedir, ticket_id: int) -> dict:
    resposta = pedir(app_da_api, f"/api/tickets/{ticket_id}")
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def classificar(app_da_api, enviar, ticket_id: int, **mudancas):
    return enviar(
        app_da_api,
        f"/api/tickets/{ticket_id}/classificacao",
        json={**CLASSIFICACAO, **mudancas},
    )


def resolver(app_da_api, requisitar, ticket_id: int):
    return requisitar(app_da_api, "POST", f"/api/tickets/{ticket_id}/resolucao")


def reabrir(app_da_api, requisitar, ticket_id: int):
    return requisitar(app_da_api, "DELETE", f"/api/tickets/{ticket_id}/resolucao")


def classificacoes(sessao, ticket_id: int) -> list[Classificacao]:
    return list(
        sessao.scalars(
            select(Classificacao)
            .where(Classificacao.ticket_id == ticket_id)
            .order_by(Classificacao.id)
        )
    )


# --- Leitura do detalhe ------------------------------------------------------


def test_detalhe_traz_a_mensagem_inteira(app_da_api, pedir, criar):
    """A listagem corta a mensagem em um resumo; o detalhe mostra o texto todo."""
    mensagem = "Primeira linha.\n\nSegunda linha, com " + "texto " * 60
    ticket = criar(nome="Bruno Lima", email="bruno@exemplo.com", mensagem=mensagem)

    lido = detalhe(app_da_api, pedir, ticket.id)
    assert lido["id"] == ticket.id
    assert lido["nome"] == "Bruno Lima"
    assert lido["email"] == "bruno@exemplo.com"
    assert lido["mensagem"] == mensagem
    assert lido["status"] == StatusTicket.PENDENTE
    assert lido["resolvido_em"] is None


def test_ticket_sem_classificacao_vem_com_classificacao_nula(app_da_api, pedir, criar):
    ticket = criar()

    assert detalhe(app_da_api, pedir, ticket.id)["classificacao"] is None


def test_detalhe_mostra_a_classificacao_da_ia(app_da_api, pedir, classificado):
    vigente = detalhe(app_da_api, pedir, classificado.id)["classificacao"]

    assert vigente["origem"] == OrigemClassificacao.IA
    assert vigente["categoria"] == Categoria.FINANCEIRO
    assert vigente["prioridade"] == Prioridade.ALTA
    assert vigente["assunto"] == "Cobrança em duplicidade"
    assert vigente["resposta_sugerida"] == "Vamos verificar a cobrança."


def test_detalhe_de_ticket_sem_resposta_sugerida(app_da_api, pedir, criar):
    """A classificação existe, mas sem resposta da IA: o campo vem nulo."""
    ticket = criar(
        status=StatusTicket.CLASSIFICADO,
        categoria=Categoria.OUTROS,
        prioridade=Prioridade.BAIXA,
        resposta_sugerida=None,
    )

    vigente = detalhe(app_da_api, pedir, ticket.id)["classificacao"]
    assert vigente["assunto"] == "Cobrança indevida"
    assert vigente["resposta_sugerida"] is None


def test_detalhe_mostra_a_correcao_como_vigente(
    app_da_api, pedir, classificado, sessao
):
    """A correção manual entra como registro novo e passa a valer."""
    sessao.add(
        Classificacao(
            ticket_id=classificado.id,
            origem=OrigemClassificacao.MANUAL,
            categoria=Categoria.CANCELAMENTO,
            prioridade=Prioridade.MEDIA,
            assunto="Pedido de cancelamento",
            resposta_sugerida=None,
        )
    )
    sessao.flush()

    vigente = detalhe(app_da_api, pedir, classificado.id)["classificacao"]
    assert vigente["origem"] == OrigemClassificacao.MANUAL
    assert vigente["categoria"] == Categoria.CANCELAMENTO
    assert vigente["assunto"] == "Pedido de cancelamento"


def test_status_e_classificacao_saem_da_mesma_consulta(
    app_da_api, pedir, classificado, sessao
):
    """Duas leituras cairiam em instantes diferentes no `READ COMMITTED`.

    Entre um comando que lê o ticket e outro que lê a classificação, uma
    classificação de outra transação entra no meio: o detalhe mostraria o status
    anterior ao lado de uma classificação já vigente. Uma consulta só não tem
    essa brecha, então o teste fixa que a leitura é uma só e traz as duas
    tabelas.
    """
    comandos: list[str] = []
    conexao = sessao.get_bind()

    @event.listens_for(conexao, "before_cursor_execute")
    def anotar(conexao, cursor, instrucao, parametros, contexto, muitos):
        if "FROM tickets" in instrucao or "FROM classificacoes" in instrucao:
            comandos.append(instrucao)

    try:
        lido = detalhe(app_da_api, pedir, classificado.id)
    finally:
        event.remove(conexao, "before_cursor_execute", anotar)

    assert lido["classificacao"]["categoria"] == Categoria.FINANCEIRO
    # Um comando só, e é ele que lê as duas tabelas.
    assert len(comandos) == 1, comandos
    assert "FROM tickets" in comandos[0]
    assert "FROM classificacoes" in comandos[0]


def test_detalhe_de_ticket_inexistente_e_404(app_da_api, pedir):
    resposta = pedir(app_da_api, "/api/tickets/9999")

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Ticket não encontrado."


def test_id_que_nao_e_numero_e_recusado(app_da_api, pedir):
    """O caminho do detalhe não pode capturar outra rota por engano."""
    resposta = pedir(app_da_api, "/api/tickets/abc")

    assert resposta.status_code == 422


# --- Classificação manual e correção ----------------------------------------


def test_classificacao_manual_grava_origem_e_status(app_da_api, enviar, criar, sessao):
    ticket = criar()

    resposta = classificar(app_da_api, enviar, ticket.id)

    assert resposta.status_code == 201, resposta.text
    (gravada,) = classificacoes(sessao, ticket.id)
    assert gravada.origem == OrigemClassificacao.MANUAL
    assert gravada.categoria == Categoria.CANCELAMENTO
    assert gravada.prioridade == Prioridade.MEDIA
    assert gravada.assunto == "Pedido de cancelamento"
    sessao.refresh(ticket)
    assert ticket.status == StatusTicket.CLASSIFICADO


def test_classificacao_manual_nao_registra_modelo_nem_versao(
    app_da_api, enviar, criar, sessao
):
    """Modelo e versão do prompt descrevem a chamada à IA, que não houve aqui."""
    ticket = criar()

    classificar(app_da_api, enviar, ticket.id)

    (gravada,) = classificacoes(sessao, ticket.id)
    assert gravada.modelo is None
    assert gravada.versao_prompt is None


def test_a_resposta_da_classificacao_traz_o_detalhe_atualizado(
    app_da_api, enviar, criar
):
    ticket = criar()

    corpo = classificar(app_da_api, enviar, ticket.id).json()

    assert corpo["status"] == StatusTicket.CLASSIFICADO
    assert corpo["classificacao"]["origem"] == OrigemClassificacao.MANUAL
    assert corpo["classificacao"]["assunto"] == "Pedido de cancelamento"


def test_revisao_manual_vira_classificado_pela_correcao(app_da_api, enviar, criar):
    ticket = criar(status=StatusTicket.REVISAO_MANUAL)

    corpo = classificar(app_da_api, enviar, ticket.id).json()

    assert corpo["status"] == StatusTicket.CLASSIFICADO


def test_correcao_preserva_a_classificacao_da_ia_no_historico(
    app_da_api, enviar, classificado, sessao
):
    classificar(app_da_api, enviar, classificado.id)

    da_ia, manual = classificacoes(sessao, classificado.id)
    assert da_ia.origem == OrigemClassificacao.IA
    assert da_ia.assunto == "Cobrança em duplicidade"
    assert manual.origem == OrigemClassificacao.MANUAL


def test_correcao_mantem_a_resolucao_do_ticket(app_da_api, enviar, criar):
    """Corrigir é um ato de triagem: não reabre nem resolve o ticket."""
    ticket = criar(
        status=StatusTicket.CLASSIFICADO,
        resolvido=True,
        categoria=Categoria.FINANCEIRO,
    )

    corpo = classificar(app_da_api, enviar, ticket.id).json()

    assert corpo["resolvido_em"] is not None


@pytest.mark.parametrize("resposta_sugerida", [None, "", "   "])
def test_classificacao_sem_resposta_sugerida(
    app_da_api, enviar, criar, sessao, resposta_sugerida
):
    """Quem classifica à mão pode só corrigir a triagem, sem escrever resposta."""
    ticket = criar()

    corpo = classificar(
        app_da_api, enviar, ticket.id, resposta_sugerida=resposta_sugerida
    ).json()

    assert corpo["classificacao"]["resposta_sugerida"] is None
    (gravada,) = classificacoes(sessao, ticket.id)
    assert gravada.resposta_sugerida is None


def test_classificacao_sem_o_campo_de_resposta(app_da_api, enviar, criar):
    ticket = criar()

    resposta = enviar(
        app_da_api,
        f"/api/tickets/{ticket.id}/classificacao",
        json={
            "categoria": "outros",
            "prioridade": "baixa",
            "assunto": "Dúvida sobre o plano",
        },
    )

    assert resposta.status_code == 201, resposta.text
    assert resposta.json()["classificacao"]["resposta_sugerida"] is None


def test_classificacao_apara_o_espaco_das_pontas(app_da_api, enviar, criar):
    ticket = criar()

    corpo = classificar(
        app_da_api,
        enviar,
        ticket.id,
        assunto="  Pedido de cancelamento  ",
        resposta_sugerida="  Vamos cuidar disso.  ",
    ).json()

    assert corpo["classificacao"]["assunto"] == "Pedido de cancelamento"
    assert corpo["classificacao"]["resposta_sugerida"] == "Vamos cuidar disso."


def test_classificar_ticket_inexistente_e_404(app_da_api, enviar):
    resposta = classificar(app_da_api, enviar, 9999)

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Ticket não encontrado."


@pytest.mark.parametrize(
    ("mudanca", "campo", "mensagem"),
    [
        ({"categoria": "suporte"}, "categoria", "Confira este campo."),
        ({"prioridade": "urgente"}, "prioridade", "Confira este campo."),
        ({"assunto": "   "}, "assunto", "Escreva o assunto do ticket."),
        ({"assunto": None}, "assunto", "Escreva o assunto do ticket."),
        (
            {"assunto": "a" * (ASSUNTO_MAXIMO + 1)},
            "assunto",
            f"Use no máximo {ASSUNTO_MAXIMO} caracteres.",
        ),
        (
            {"resposta_sugerida": "r" * (RESPOSTA_MAXIMA + 1)},
            "resposta_sugerida",
            f"Use no máximo {RESPOSTA_MAXIMA} caracteres.",
        ),
        (
            {"assunto": "Cobrança\x00 indevida"},
            "assunto",
            "Esse texto tem um caractere inválido. Apague e digite de novo.",
        ),
        (
            {"resposta_sugerida": "Resposta\x00"},
            "resposta_sugerida",
            "Esse texto tem um caractere inválido. Apague e digite de novo.",
        ),
        ({"urgencia": "alta"}, "urgencia", "Campo não esperado neste envio."),
    ],
)
def test_classificacao_invalida_e_recusada(
    app_da_api, enviar, criar, sessao, mudanca, campo, mensagem
):
    ticket = criar()

    resposta = classificar(app_da_api, enviar, ticket.id, **mudanca)

    assert resposta.status_code == 422, resposta.text
    assert resposta.json()["erros"] == [{"campo": campo, "mensagem": mensagem}]
    # Nada é gravado: o ticket continua pendente e sem classificação.
    assert classificacoes(sessao, ticket.id) == []
    sessao.refresh(ticket)
    assert ticket.status == StatusTicket.PENDENTE


@pytest.mark.parametrize(
    ("ausente", "mensagem"),
    [
        ("categoria", "Escolha a categoria."),
        ("prioridade", "Escolha a prioridade."),
        ("assunto", "Escreva o assunto do ticket."),
    ],
)
def test_campo_obrigatorio_ausente_pede_o_dado(
    app_da_api, enviar, criar, ausente, mensagem
):
    """O aviso diz o que falta, em vez do texto genérico de campo inválido."""
    ticket = criar()
    corpo = {campo: valor for campo, valor in CLASSIFICACAO.items() if campo != ausente}

    resposta = enviar(app_da_api, f"/api/tickets/{ticket.id}/classificacao", json=corpo)

    assert resposta.status_code == 422, resposta.text
    assert resposta.json()["erros"] == [{"campo": ausente, "mensagem": mensagem}]


def test_assunto_no_limite_e_aceito(app_da_api, enviar, criar):
    ticket = criar()

    resposta = classificar(app_da_api, enviar, ticket.id, assunto="a" * ASSUNTO_MAXIMO)

    assert resposta.status_code == 201, resposta.text


# --- Resolução e reabertura --------------------------------------------------


def test_resolver_preenche_a_data_e_mantem_o_status(
    app_da_api, requisitar, classificado
):
    resposta = resolver(app_da_api, requisitar, classificado.id)

    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["resolvido_em"] is not None
    assert corpo["status"] == StatusTicket.CLASSIFICADO


@pytest.mark.parametrize("status", [StatusTicket.PENDENTE, StatusTicket.REVISAO_MANUAL])
def test_so_ticket_classificado_pode_ser_resolvido(
    app_da_api, requisitar, criar, sessao, status
):
    ticket = criar(status=status)

    resposta = resolver(app_da_api, requisitar, ticket.id)

    assert resposta.status_code == 409
    assert resposta.json()["detail"] == (
        "Só um ticket classificado pode ser marcado como resolvido."
    )
    sessao.refresh(ticket)
    assert ticket.resolvido_em is None


def test_classificar_a_mao_libera_a_resolucao(app_da_api, enviar, requisitar, criar):
    """Um pendente não pode ser resolvido; depois da classificação manual, pode."""
    ticket = criar()
    assert resolver(app_da_api, requisitar, ticket.id).status_code == 409

    classificar(app_da_api, enviar, ticket.id)

    assert resolver(app_da_api, requisitar, ticket.id).status_code == 200


def test_resolver_de_novo_mantem_a_primeira_data(app_da_api, requisitar, classificado):
    primeira = resolver(app_da_api, requisitar, classificado.id).json()["resolvido_em"]

    segunda = resolver(app_da_api, requisitar, classificado.id).json()["resolvido_em"]

    assert segunda == primeira


def test_reabrir_deixa_a_data_nula_e_mantem_o_status(
    app_da_api, requisitar, criar, sessao
):
    ticket = criar(
        status=StatusTicket.CLASSIFICADO,
        resolvido=True,
        categoria=Categoria.FINANCEIRO,
    )

    corpo = reabrir(app_da_api, requisitar, ticket.id).json()

    assert corpo["resolvido_em"] is None
    assert corpo["status"] == StatusTicket.CLASSIFICADO
    sessao.refresh(ticket)
    assert ticket.resolvido_em is None


def test_reabrir_preserva_a_classificacao(app_da_api, requisitar, criar, sessao):
    ticket = criar(
        status=StatusTicket.CLASSIFICADO,
        resolvido=True,
        categoria=Categoria.FINANCEIRO,
    )

    corpo = reabrir(app_da_api, requisitar, ticket.id).json()

    assert corpo["classificacao"]["categoria"] == Categoria.FINANCEIRO
    assert len(classificacoes(sessao, ticket.id)) == 1


def test_reabrir_ticket_aberto_nao_muda_nada(app_da_api, requisitar, classificado):
    corpo = reabrir(app_da_api, requisitar, classificado.id).json()

    assert corpo["resolvido_em"] is None
    assert corpo["status"] == StatusTicket.CLASSIFICADO


def test_resolver_e_reabrir_em_sequencia(app_da_api, requisitar, classificado):
    assert resolver(app_da_api, requisitar, classificado.id).json()["resolvido_em"]
    assert (
        reabrir(app_da_api, requisitar, classificado.id).json()["resolvido_em"] is None
    )
    assert resolver(app_da_api, requisitar, classificado.id).json()["resolvido_em"]


def test_resolucao_de_ticket_inexistente_e_404(app_da_api, requisitar):
    assert resolver(app_da_api, requisitar, 9999).status_code == 404
    assert reabrir(app_da_api, requisitar, 9999).status_code == 404


def test_o_painel_segue_a_resolucao_feita_no_detalhe(
    app_da_api, pedir, requisitar, classificado
):
    """O recorte de Abertos do painel usa o mesmo campo que o detalhe preenche."""

    def ids(resolucao: str) -> list[int]:
        resposta = pedir(app_da_api, "/api/tickets", params={"resolucao": resolucao})
        return [linha["id"] for linha in resposta.json()]

    assert ids("abertos") == [classificado.id]

    resolver(app_da_api, requisitar, classificado.id)
    assert ids("abertos") == []
    assert ids("resolvidos") == [classificado.id]

    reabrir(app_da_api, requisitar, classificado.id)
    assert ids("abertos") == [classificado.id]
