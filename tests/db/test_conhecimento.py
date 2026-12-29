"""O que o banco garante sobre os artigos e sobre as regras usadas.

Os limites de tamanho ficam no banco, e não só na API, porque a carga das regras
iniciais grava direto, sem passar pelos esquemas. O histórico é o outro ponto: a
cópia do texto gravada junto da classificação não pode mudar quando o artigo
muda.
"""

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.db.modelos import Artigo, ArtigoDaClassificacao, Classificacao, Ticket
from app.formatos import (
    CONTEUDO_DE_ARTIGO_MAXIMO,
    TITULO_DE_ARTIGO_MAXIMO,
    Categoria,
    OrigemClassificacao,
    Prioridade,
    StatusTicket,
)


def _artigo(**campos) -> Artigo:
    return Artigo(
        **{
            "titulo": "Reembolso da assinatura",
            "conteudo": "Devolvemos o valor em até 7 dias.",
            **campos,
        }
    )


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
def classificacao_da_ia(sessao) -> Classificacao:
    """Um ticket já classificado pela IA, que é quem usa as regras."""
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
    return classificacao


def test_o_artigo_nasce_ativo_e_com_as_duas_datas(sessao):
    artigo = _artigo()
    sessao.add(artigo)
    sessao.flush()
    sessao.refresh(artigo)

    assert artigo.ativo is True
    assert artigo.criado_em is not None
    assert artigo.atualizado_em is not None
    assert artigo.chave is None
    assert artigo.categoria is None


@pytest.mark.parametrize(
    ("campos", "restricao"),
    [
        ({"titulo": ""}, "ck_artigos_titulo"),
        ({"titulo": "   "}, "ck_artigos_titulo"),
        ({"titulo": "t" * (TITULO_DE_ARTIGO_MAXIMO + 1)}, "ck_artigos_titulo"),
        ({"conteudo": ""}, "ck_artigos_conteudo"),
        ({"conteudo": "c" * (CONTEUDO_DE_ARTIGO_MAXIMO + 1)}, "ck_artigos_conteudo"),
    ],
)
def test_o_banco_recusa_artigo_fora_dos_limites(sessao, campos, restricao):
    sessao.add(_artigo(**campos))

    with pytest.raises(IntegrityError, match=restricao):
        sessao.flush()


def test_o_titulo_e_o_conteudo_no_limite_sao_aceitos(sessao):
    artigo = _artigo(
        titulo="t" * TITULO_DE_ARTIGO_MAXIMO,
        conteudo="c" * CONTEUDO_DE_ARTIGO_MAXIMO,
    )
    sessao.add(artigo)
    sessao.flush()

    assert artigo.id is not None


def test_a_chave_de_uma_regra_inicial_e_unica(sessao):
    sessao.add(_artigo(chave="reembolso-de-assinatura"))
    sessao.flush()
    sessao.add(_artigo(chave="reembolso-de-assinatura", titulo="Outra redação"))

    with pytest.raises(IntegrityError, match="ux_artigos_chave"):
        sessao.flush()


def test_varios_artigos_do_painel_convivem_sem_chave(sessao):
    """O índice é parcial: a unicidade vale só para as regras do arquivo."""
    sessao.add_all([_artigo(titulo="Uma"), _artigo(titulo="Outra")])
    sessao.flush()

    sem_chave = sessao.scalars(select(Artigo.titulo).where(Artigo.chave.is_(None))).all()
    assert sorted(sem_chave) == ["Outra", "Uma"]


def test_editar_a_regra_depois_nao_muda_o_historico(sessao, classificacao_da_ia):
    """O ponto da cópia: a sugestão nasceu do texto da época, não do de hoje."""
    artigo = _artigo(chave="reembolso-de-assinatura")
    sessao.add(artigo)
    sessao.flush()
    usada = ArtigoDaClassificacao(
        classificacao_id=classificacao_da_ia.id,
        artigo_id=artigo.id,
        titulo=artigo.titulo,
        conteudo=artigo.conteudo,
    )
    sessao.add(usada)
    sessao.flush()

    artigo.titulo = "Reembolso em 15 dias"
    artigo.conteudo = "O prazo mudou para 15 dias corridos."
    sessao.flush()
    sessao.refresh(usada)

    assert usada.titulo == "Reembolso da assinatura"
    assert usada.conteudo == "Devolvemos o valor em até 7 dias."
    assert usada.artigo_id == artigo.id


def test_desativar_a_regra_nao_apaga_o_historico(sessao, classificacao_da_ia):
    artigo = _artigo()
    sessao.add(artigo)
    sessao.flush()
    sessao.add(
        ArtigoDaClassificacao(
            classificacao_id=classificacao_da_ia.id,
            artigo_id=artigo.id,
            titulo=artigo.titulo,
            conteudo=artigo.conteudo,
        )
    )
    sessao.flush()

    artigo.ativo = False
    sessao.flush()

    guardadas = sessao.scalars(
        select(ArtigoDaClassificacao).where(
            ArtigoDaClassificacao.classificacao_id == classificacao_da_ia.id
        )
    ).all()
    assert [usada.titulo for usada in guardadas] == ["Reembolso da assinatura"]


def test_a_mesma_regra_entra_uma_vez_por_classificacao(sessao, classificacao_da_ia):
    """A IA pode repetir o mesmo id na resposta, e isso não é uma segunda regra."""
    artigo = _artigo()
    sessao.add(artigo)
    sessao.flush()
    for _ in range(2):
        sessao.add(
            ArtigoDaClassificacao(
                classificacao_id=classificacao_da_ia.id,
                artigo_id=artigo.id,
                titulo=artigo.titulo,
                conteudo=artigo.conteudo,
            )
        )

    with pytest.raises(IntegrityError, match="ux_classificacao_artigos"):
        sessao.flush()


def test_a_regra_usada_precisa_apontar_para_um_artigo_existente(
    sessao, classificacao_da_ia
):
    """Não existe exclusão de artigo, então a chave estrangeira nunca fica órfã."""
    sessao.add(
        ArtigoDaClassificacao(
            classificacao_id=classificacao_da_ia.id,
            artigo_id=10_000,
            titulo="Regra que não existe",
            conteudo="Texto.",
        )
    )

    with pytest.raises(IntegrityError, match="artigo_id"):
        sessao.flush()
