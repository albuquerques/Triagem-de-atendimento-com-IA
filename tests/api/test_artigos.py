"""As rotas da base de conhecimento e as regras usadas no detalhe do ticket.

A tela da T22 vai listar, criar, editar, ativar e desativar artigos por aqui, e
mostrar no detalhe as regras que a classificação usou, com o texto da época.
"""

import pytest
from sqlalchemy import delete, select

from app.db.modelos import Artigo, ArtigoDaClassificacao, Classificacao, Ticket
from app.formatos import (
    CONTEUDO_DE_ARTIGO_MAXIMO,
    TITULO_DE_ARTIGO_MAXIMO,
    Categoria,
    OrigemClassificacao,
    Prioridade,
    StatusTicket,
)

ARTIGO = {
    "titulo": "Reembolso da assinatura",
    "conteudo": "Devolvemos o valor em até 7 dias.",
    "categoria": Categoria.FINANCEIRO.value,
}


@pytest.fixture(autouse=True)
def base_vazia(sessao):
    """Cada teste começa sem artigo nenhum, dentro da própria transação.

    O banco de teste pode ter as regras iniciais carregadas por quem estiver
    medindo a busca, e as contagens e listagens daqui não podem depender disso.
    A limpeza é desfeita junto com o teste.
    """
    sessao.execute(delete(ArtigoDaClassificacao))
    sessao.execute(delete(Artigo))
    sessao.flush()


@pytest.fixture
def editar(requisitar):
    def fazer_put(app, caminho, **kwargs):
        return requisitar(app, "PUT", caminho, **kwargs)

    return fazer_put


@pytest.fixture
def apagar(requisitar):
    def fazer_delete(app, caminho, **kwargs):
        return requisitar(app, "DELETE", caminho, **kwargs)

    return fazer_delete


@pytest.fixture
def gravar_artigo(sessao):
    def gravar(**campos) -> Artigo:
        artigo = Artigo(
            **{
                "titulo": "Pausa da assinatura",
                "conteudo": "A pausa vale por até 3 meses.",
                **campos,
            }
        )
        sessao.add(artigo)
        sessao.flush()
        return artigo

    return gravar


@pytest.fixture
def ticket_classificado(sessao):
    """Ticket com uma classificação da IA, onde as regras usadas aparecem."""

    def criar(regras: list[Artigo] | None = None) -> Ticket:
        ticket = Ticket(
            nome="Cliente fictício",
            email="cliente@example.test",
            mensagem="Quero reembolso.",
            status=StatusTicket.CLASSIFICADO,
        )
        sessao.add(ticket)
        sessao.flush()
        classificacao = Classificacao(
            ticket_id=ticket.id,
            origem=OrigemClassificacao.IA,
            categoria=Categoria.FINANCEIRO,
            prioridade=Prioridade.MEDIA,
            assunto="Pedido de reembolso",
            resposta_sugerida="O prazo de reembolso é de 7 dias.",
        )
        sessao.add(classificacao)
        sessao.flush()
        for artigo in regras or []:
            sessao.add(
                ArtigoDaClassificacao(
                    classificacao_id=classificacao.id,
                    artigo_id=artigo.id,
                    titulo=artigo.titulo,
                    conteudo=artigo.conteudo,
                )
            )
        sessao.flush()
        return ticket

    return criar


def test_criar_grava_a_regra_ja_ativa(app_da_api, enviar, sessao):
    resposta = enviar(app_da_api, "/api/artigos", json=ARTIGO)

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["titulo"] == ARTIGO["titulo"]
    assert corpo["conteudo"] == ARTIGO["conteudo"]
    assert corpo["categoria"] == Categoria.FINANCEIRO
    assert corpo["ativo"] is True
    # A chave identifica as regras do arquivo versionado, não o que o painel cria.
    assert corpo["chave"] is None
    assert sessao.get(Artigo, corpo["id"]).titulo == ARTIGO["titulo"]


def test_criar_sem_categoria_e_aceito(app_da_api, enviar):
    """Uma regra pode valer para mais de uma categoria, então ela é opcional."""
    resposta = enviar(
        app_da_api,
        "/api/artigos",
        json={"titulo": "Só texto no Telegram", "conteudo": "O bot lê apenas texto."},
    )

    assert resposta.status_code == 201
    assert resposta.json()["categoria"] is None


@pytest.mark.parametrize(
    "campos",
    [
        {"titulo": ""},
        {"titulo": "   "},
        {"titulo": "t" * (TITULO_DE_ARTIGO_MAXIMO + 1)},
        {"conteudo": ""},
        {"conteudo": "c" * (CONTEUDO_DE_ARTIGO_MAXIMO + 1)},
        {"titulo": "Com caractere nulo\x00"},
        {"categoria": "inexistente"},
        {"ativo": True},
    ],
)
def test_criar_fora_do_formato_responde_422(app_da_api, enviar, campos):
    resposta = enviar(app_da_api, "/api/artigos", json={**ARTIGO, **campos})

    assert resposta.status_code == 422


def test_criar_no_limite_e_aceito(app_da_api, enviar):
    resposta = enviar(
        app_da_api,
        "/api/artigos",
        json={
            "titulo": "t" * TITULO_DE_ARTIGO_MAXIMO,
            "conteudo": "c" * CONTEUDO_DE_ARTIGO_MAXIMO,
        },
    )

    assert resposta.status_code == 201


def test_listar_traz_ativos_e_inativos_em_ordem_de_titulo(
    app_da_api, pedir, gravar_artigo
):
    gravar_artigo(titulo="Pausa da assinatura")
    gravar_artigo(titulo="Cancelamento", ativo=False)
    gravar_artigo(titulo="Reembolso")

    corpo = pedir(app_da_api, "/api/artigos").json()

    assert [item["titulo"] for item in corpo] == [
        "Cancelamento",
        "Pausa da assinatura",
        "Reembolso",
    ]


@pytest.mark.parametrize(
    ("filtro", "esperado"),
    [("true", ["Pausa da assinatura"]), ("false", ["Cancelamento"])],
)
def test_listar_filtra_por_ativo(app_da_api, pedir, gravar_artigo, filtro, esperado):
    gravar_artigo(titulo="Pausa da assinatura")
    gravar_artigo(titulo="Cancelamento", ativo=False)

    corpo = pedir(app_da_api, f"/api/artigos?ativo={filtro}").json()

    assert [item["titulo"] for item in corpo] == esperado


def test_obter_pelo_id(app_da_api, pedir, gravar_artigo):
    artigo = gravar_artigo()

    corpo = pedir(app_da_api, f"/api/artigos/{artigo.id}").json()

    assert corpo["id"] == artigo.id
    assert corpo["conteudo"] == "A pausa vale por até 3 meses."


@pytest.mark.parametrize(
    ("metodo", "caminho"),
    [
        ("GET", "/api/artigos/9999"),
        ("PUT", "/api/artigos/9999"),
        ("POST", "/api/artigos/9999/ativacao"),
        ("DELETE", "/api/artigos/9999/ativacao"),
    ],
)
def test_artigo_inexistente_responde_404(requisitar, app_da_api, metodo, caminho):
    resposta = requisitar(app_da_api, metodo, caminho, json=ARTIGO)

    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Artigo não encontrado."


def test_editar_reescreve_o_texto_e_marca_a_data(
    app_da_api, editar, gravar_artigo, sessao
):
    artigo = gravar_artigo(chave="pausa-da-assinatura")
    antes = artigo.atualizado_em

    resposta = editar(
        app_da_api,
        f"/api/artigos/{artigo.id}",
        json={"titulo": "Pausa por até 6 meses", "conteudo": "O prazo mudou."},
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["titulo"] == "Pausa por até 6 meses"
    assert corpo["conteudo"] == "O prazo mudou."
    assert corpo["categoria"] is None
    # A chave não se perde na edição: a carga continua reconhecendo a regra.
    assert corpo["chave"] == "pausa-da-assinatura"
    sessao.refresh(artigo)
    assert artigo.atualizado_em >= antes


def test_editar_nao_muda_a_ativacao(app_da_api, editar, gravar_artigo):
    """Ativar e desativar são ações próprias, não um efeito da edição do texto."""
    artigo = gravar_artigo(ativo=False)

    corpo = editar(
        app_da_api,
        f"/api/artigos/{artigo.id}",
        json={"titulo": "Pausa da assinatura", "conteudo": "Texto novo."},
    ).json()

    assert corpo["ativo"] is False


def test_desativar_e_ativar_de_novo(app_da_api, enviar, apagar, gravar_artigo):
    artigo = gravar_artigo()

    assert apagar(app_da_api, f"/api/artigos/{artigo.id}/ativacao").json()["ativo"] is False
    assert (
        enviar(app_da_api, f"/api/artigos/{artigo.id}/ativacao").json()["ativo"] is True
    )


def test_repetir_a_acao_de_ativacao_nao_muda_nada(app_da_api, apagar, gravar_artigo):
    """A tela não precisa adivinhar o estado antes de agir."""
    artigo = gravar_artigo()

    primeira = apagar(app_da_api, f"/api/artigos/{artigo.id}/ativacao").json()
    segunda = apagar(app_da_api, f"/api/artigos/{artigo.id}/ativacao").json()

    assert primeira == segunda


def test_desativar_nao_apaga_o_artigo(app_da_api, apagar, pedir, gravar_artigo, sessao):
    """Não existe exclusão: o artigo continua gravado e pode voltar."""
    artigo = gravar_artigo()

    apagar(app_da_api, f"/api/artigos/{artigo.id}/ativacao")

    assert sessao.scalar(select(Artigo).where(Artigo.id == artigo.id)) is not None
    assert pedir(app_da_api, f"/api/artigos/{artigo.id}").status_code == 200


def test_o_detalhe_traz_as_regras_que_a_classificacao_usou(
    app_da_api, pedir, gravar_artigo, ticket_classificado
):
    artigo = gravar_artigo(titulo="Reembolso", conteudo="Devolvemos em até 7 dias.")
    ticket = ticket_classificado([artigo])

    corpo = pedir(app_da_api, f"/api/tickets/{ticket.id}").json()

    assert corpo["classificacao"]["regras"] == [
        {
            "artigo_id": artigo.id,
            "titulo": "Reembolso",
            "conteudo": "Devolvemos em até 7 dias.",
        }
    ]


def test_o_detalhe_mostra_o_texto_da_epoca_mesmo_depois_da_edicao(
    app_da_api, pedir, editar, gravar_artigo, ticket_classificado
):
    """A sugestão nasceu daquela redação; o texto de hoje contaria outra história."""
    artigo = gravar_artigo(titulo="Reembolso", conteudo="Devolvemos em até 7 dias.")
    ticket = ticket_classificado([artigo])

    editar(
        app_da_api,
        f"/api/artigos/{artigo.id}",
        json={"titulo": "Reembolso em 15 dias", "conteudo": "O prazo mudou."},
    )
    corpo = pedir(app_da_api, f"/api/tickets/{ticket.id}").json()

    (regra,) = corpo["classificacao"]["regras"]
    assert regra["titulo"] == "Reembolso"
    assert regra["conteudo"] == "Devolvemos em até 7 dias."
    assert regra["artigo_id"] == artigo.id


def test_o_detalhe_mostra_o_texto_da_epoca_mesmo_com_a_regra_desativada(
    app_da_api, pedir, apagar, gravar_artigo, ticket_classificado
):
    artigo = gravar_artigo(titulo="Reembolso", conteudo="Devolvemos em até 7 dias.")
    ticket = ticket_classificado([artigo])

    apagar(app_da_api, f"/api/artigos/{artigo.id}/ativacao")
    corpo = pedir(app_da_api, f"/api/tickets/{ticket.id}").json()

    assert corpo["classificacao"]["regras"][0]["titulo"] == "Reembolso"


def test_classificacao_sem_regra_vem_com_a_lista_vazia(
    app_da_api, pedir, ticket_classificado
):
    """É o caso de toda classificação manual e de tudo que veio antes da v1.2."""
    ticket = ticket_classificado()

    corpo = pedir(app_da_api, f"/api/tickets/{ticket.id}").json()

    assert corpo["classificacao"]["regras"] == []


def test_a_correcao_que_mantem_a_resposta_conserva_as_regras(
    app_da_api, pedir, enviar, gravar_artigo, ticket_classificado
):
    """Corrigir só a categoria não muda a resposta, então as regras continuam valendo."""
    artigo = gravar_artigo(titulo="Reembolso", conteudo="Devolvemos em até 7 dias.")
    ticket = ticket_classificado([artigo])

    resposta = enviar(
        app_da_api,
        f"/api/tickets/{ticket.id}/classificacao",
        json={
            "categoria": Categoria.CANCELAMENTO.value,
            "prioridade": Prioridade.ALTA.value,
            "assunto": "Pedido de reembolso",
            "resposta_sugerida": "O prazo de reembolso é de 7 dias.",
        },
    )

    assert resposta.status_code == 201
    corpo = resposta.json()["classificacao"]
    assert corpo["origem"] == OrigemClassificacao.MANUAL
    assert corpo["categoria"] == Categoria.CANCELAMENTO
    assert corpo["regras"] == [
        {
            "artigo_id": artigo.id,
            "titulo": "Reembolso",
            "conteudo": "Devolvemos em até 7 dias.",
        }
    ]
    # E continuam lá quando a tela recarrega o detalhe.
    assert pedir(app_da_api, f"/api/tickets/{ticket.id}").json()["classificacao"][
        "regras"
    ] == corpo["regras"]


def test_a_correcao_herda_as_regras_na_ordem_em_que_foram_oferecidas(
    app_da_api, enviar, gravar_artigo, ticket_classificado
):
    primeira = gravar_artigo(titulo="Reembolso", conteudo="Em até 7 dias.")
    segunda = gravar_artigo(titulo="Cancelamento", conteudo="Vale na renovação.")
    ticket = ticket_classificado([primeira, segunda])

    corpo = enviar(
        app_da_api,
        f"/api/tickets/{ticket.id}/classificacao",
        json={
            "categoria": Categoria.CANCELAMENTO.value,
            "prioridade": Prioridade.MEDIA.value,
            "assunto": "Pedido de reembolso",
            "resposta_sugerida": "O prazo de reembolso é de 7 dias.",
        },
    ).json()

    assert [regra["titulo"] for regra in corpo["classificacao"]["regras"]] == [
        "Reembolso",
        "Cancelamento",
    ]


def test_a_correcao_herdada_guarda_o_texto_da_epoca(
    app_da_api, enviar, editar, gravar_artigo, ticket_classificado
):
    """A cópia atravessa a correção: ela é do que estava gravado, não do artigo de hoje."""
    artigo = gravar_artigo(titulo="Reembolso", conteudo="Devolvemos em até 7 dias.")
    ticket = ticket_classificado([artigo])
    editar(
        app_da_api,
        f"/api/artigos/{artigo.id}",
        json={"titulo": "Reembolso em 15 dias", "conteudo": "O prazo mudou."},
    )

    corpo = enviar(
        app_da_api,
        f"/api/tickets/{ticket.id}/classificacao",
        json={
            "categoria": Categoria.FINANCEIRO.value,
            "prioridade": Prioridade.ALTA.value,
            "assunto": "Pedido de reembolso",
            "resposta_sugerida": "O prazo de reembolso é de 7 dias.",
        },
    ).json()

    (regra,) = corpo["classificacao"]["regras"]
    assert regra["titulo"] == "Reembolso"
    assert regra["conteudo"] == "Devolvemos em até 7 dias."


@pytest.mark.parametrize(
    ("resposta", "motivo"),
    [
        ("Outro texto para o cliente.", "reescrita"),
        (None, "apagada"),
    ],
)
def test_a_correcao_que_muda_a_resposta_nao_herda_as_regras(
    app_da_api, enviar, gravar_artigo, ticket_classificado, resposta, motivo
):
    """Resposta nova não veio daquelas regras, então dizer que veio seria falso."""
    artigo = gravar_artigo(titulo="Reembolso", conteudo="Devolvemos em até 7 dias.")
    ticket = ticket_classificado([artigo])

    corpo = enviar(
        app_da_api,
        f"/api/tickets/{ticket.id}/classificacao",
        json={
            "categoria": Categoria.FINANCEIRO.value,
            "prioridade": Prioridade.ALTA.value,
            "assunto": "Pedido de reembolso",
            "resposta_sugerida": resposta,
        },
    ).json()

    assert corpo["classificacao"]["regras"] == [], motivo


def test_a_classificacao_manual_do_zero_nao_inventa_regra(
    app_da_api, enviar, sessao
):
    """Ticket sem classificação anterior não tem de onde herdar."""
    ticket = Ticket(
        nome="Cliente fictício",
        email="cliente@example.test",
        mensagem="Quero reembolso.",
    )
    sessao.add(ticket)
    sessao.flush()

    corpo = enviar(
        app_da_api,
        f"/api/tickets/{ticket.id}/classificacao",
        json={
            "categoria": Categoria.FINANCEIRO.value,
            "prioridade": Prioridade.ALTA.value,
            "assunto": "Pedido de reembolso",
            "resposta_sugerida": "Vamos conferir.",
        },
    ).json()

    assert corpo["classificacao"]["regras"] == []


def test_duas_correcoes_seguidas_nao_duplicam_as_regras(
    app_da_api, enviar, gravar_artigo, ticket_classificado
):
    """A segunda correção herda da primeira, que já havia herdado da IA."""
    artigo = gravar_artigo(titulo="Reembolso", conteudo="Devolvemos em até 7 dias.")
    ticket = ticket_classificado([artigo])
    correcao = {
        "categoria": Categoria.FINANCEIRO.value,
        "prioridade": Prioridade.ALTA.value,
        "assunto": "Pedido de reembolso",
        "resposta_sugerida": "O prazo de reembolso é de 7 dias.",
    }

    enviar(app_da_api, f"/api/tickets/{ticket.id}/classificacao", json=correcao)
    corpo = enviar(
        app_da_api,
        f"/api/tickets/{ticket.id}/classificacao",
        json={**correcao, "prioridade": Prioridade.MEDIA.value},
    ).json()

    assert corpo["classificacao"]["regras"] == [
        {
            "artigo_id": artigo.id,
            "titulo": "Reembolso",
            "conteudo": "Devolvemos em até 7 dias.",
        }
    ]


def test_as_regras_vem_na_ordem_em_que_foram_oferecidas(
    app_da_api, pedir, gravar_artigo, ticket_classificado
):
    primeira = gravar_artigo(titulo="Reembolso", conteudo="Em até 7 dias.")
    segunda = gravar_artigo(titulo="Cancelamento", conteudo="Vale na renovação.")
    ticket = ticket_classificado([primeira, segunda])

    corpo = pedir(app_da_api, f"/api/tickets/{ticket.id}").json()

    assert [regra["titulo"] for regra in corpo["classificacao"]["regras"]] == [
        "Reembolso",
        "Cancelamento",
    ]
