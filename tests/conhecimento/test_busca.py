"""A busca das regras que combinam com a mensagem do cliente.

O que importa aqui é o comportamento que o worker e a avaliação vão ver: o
título pesa mais que o conteúdo, as palavras se unem por OU, no máximo três
regras voltam, artigo desativado não aparece e uma mensagem sem palavra útil
devolve lista vazia.
"""

import pytest

from app.conhecimento.busca import LIMITE_DE_RESULTADOS, buscar_artigos
from app.db.modelos import Artigo
from app.formatos import Categoria


def _artigo(titulo: str, conteudo: str, *, ativo: bool = True) -> Artigo:
    return Artigo(titulo=titulo, conteudo=conteudo, ativo=ativo)


@pytest.fixture
def gravar(sessao):
    """Grava artigos e devolve os ids na ordem em que foram passados."""

    def gravar_artigos(*artigos: Artigo) -> list[int]:
        sessao.add_all(artigos)
        sessao.flush()
        return [artigo.id for artigo in artigos]

    return gravar_artigos


def test_encontra_a_regra_pelo_assunto_da_mensagem(sessao, gravar):
    reembolso, _ = gravar(
        _artigo("Reembolso da assinatura", "Devolvemos o valor em até 7 dias."),
        _artigo("Certificado de conclusão", "O certificado sai em 24 horas."),
    )

    achados = buscar_artigos(sessao, "Quero pedir reembolso da minha assinatura")

    assert [achado.id for achado in achados] == [reembolso]


def test_o_titulo_pesa_mais_que_o_conteudo(sessao, gravar):
    """Duas regras citam “pausa”; vence a que trata do assunto, não a que o cita."""
    no_conteudo, no_titulo = gravar(
        _artigo(
            "Cancelamento da assinatura",
            "Quem pede cancelamento por falta de tempo pode preferir a pausa.",
        ),
        _artigo("Pausa da assinatura", "A pausa vale por até 3 meses."),
    )

    achados = buscar_artigos(sessao, "Como faço para pausar?")

    assert [achado.id for achado in achados] == [no_titulo, no_conteudo]


def test_as_palavras_da_mensagem_se_unem_por_ou(sessao, gravar):
    """Com E, uma palavra fora do vocabulário da base zeraria a busca inteira."""
    senha, = gravar(_artigo("Senha esquecida", "Use “Esqueci minha senha”."))

    achados = buscar_artigos(
        sessao, "Bom dia, perdi a senha do aplicativo que vocês indicaram ontem"
    )

    assert [achado.id for achado in achados] == [senha]


def test_devolve_no_maximo_tres_regras(sessao, gravar):
    gravar(
        *[
            _artigo(f"Assinatura {numero}", "Regra sobre a assinatura.")
            for numero in range(1, 6)
        ]
    )

    achados = buscar_artigos(sessao, "Tenho uma dúvida sobre a assinatura")

    assert len(achados) == LIMITE_DE_RESULTADOS == 3


def test_artigo_desativado_fica_fora_dos_resultados(sessao, gravar):
    """Desativar é o jeito de tirar uma regra do ar: não existe exclusão."""
    ativo, _ = gravar(
        _artigo("Reembolso em 7 dias", "Prazo atual de reembolso."),
        _artigo("Reembolso antigo", "Reembolso em 30 dias.", ativo=False),
    )

    achados = buscar_artigos(sessao, "Qual é o prazo de reembolso?")

    assert [achado.id for achado in achados] == [ativo]


def test_a_regra_volta_aos_resultados_quando_e_reativada(sessao, gravar):
    (artigo_id,) = gravar(
        _artigo("Pausa da assinatura", "A pausa vale por até 3 meses.", ativo=False)
    )
    assert buscar_artigos(sessao, "Posso pausar a assinatura?") == []

    sessao.get(Artigo, artigo_id).ativo = True
    sessao.flush()

    achados = buscar_artigos(sessao, "Posso pausar a assinatura?")
    assert [achado.id for achado in achados] == [artigo_id]


@pytest.mark.parametrize("mensagem", ["oi", "Oi!", "   ", "Olá", "???"])
def test_mensagem_sem_palavra_util_devolve_lista_vazia(sessao, gravar, mensagem):
    """Sem regra, a classificação segue normalmente — só não recebe texto de apoio."""
    gravar(_artigo("Reembolso da assinatura", "Devolvemos em até 7 dias."))

    assert buscar_artigos(sessao, mensagem) == []


def test_encontra_a_regra_com_as_palavras_acentuadas(sessao, gravar):
    """A mensagem e a regra usam os mesmos acentos: é o caso comum."""
    tecnico, _ = gravar(
        _artigo("Aula que não carrega", "O vídeo pode travar na conexão lenta."),
        _artigo("Certificado de conclusão", "O certificado sai em 24 horas."),
    )

    achados = buscar_artigos(sessao, "O vídeo da aula não carrega")

    assert [achado.id for achado in achados] == [tecnico]


def test_o_acento_faz_parte_da_palavra_para_o_banco(sessao, gravar):
    """Limitação conhecida: `portuguese` distingue o acento na maior parte das palavras.

    “vídeo” e “video” viram radicais diferentes, então quem escreve sem acento
    não encontra a regra por essa palavra. Ignorar o acento pediria a extensão
    `unaccent`, que está fora do escopo da v1. O teste registra o comportamento
    de hoje para a decisão ficar visível a quem for mexer na busca.
    """
    (tecnico,) = gravar(_artigo("Vídeo da aula", "Quando a imagem congela."))

    assert [achado.id for achado in buscar_artigos(sessao, "vídeo")] == [tecnico]
    assert buscar_artigos(sessao, "video") == []


def test_a_cedilha_some_no_radical_e_a_palavra_casa_dos_dois_jeitos(sessao, gravar):
    """Nem todo acento separa: o radical de “cobrança” e o de “cobranca” coincidem.

    O stemmer do idioma corta a terminação antes de o acento importar. Vale a
    pena saber: a limitação do acento não é uniforme, e justamente a palavra mais
    comum do financeiro escapa dela.
    """
    (cobranca,) = gravar(
        _artigo("Cobrança duplicada", "Conferimos a duplicidade antes do estorno.")
    )

    for escrita in ("cobrança repetida", "cobranca repetida"):
        assert [achado.id for achado in buscar_artigos(sessao, escrita)] == [cobranca]


def test_a_pontuacao_da_mensagem_nao_vira_operador_de_busca(sessao, gravar):
    """Um hífen ou aspas na frase do cliente não podem mudar o sentido da busca."""
    (senha,) = gravar(_artigo("Senha esquecida", "Use “Esqueci minha senha”."))

    achados = buscar_artigos(sessao, 'perdi a "senha" -- e preciso entrar hoje')

    assert [achado.id for achado in achados] == [senha]


def test_a_mesma_mensagem_devolve_sempre_a_mesma_ordem(sessao, gravar):
    """Sem ordem estável não dá para medir a busca entre uma rodada e outra."""
    gravar(
        *[
            _artigo(f"Assinatura {numero}", "Regra sobre a assinatura.")
            for numero in range(1, 5)
        ]
    )
    mensagem = "Dúvida sobre a assinatura"

    primeira = [achado.id for achado in buscar_artigos(sessao, mensagem)]
    segunda = [achado.id for achado in buscar_artigos(sessao, mensagem)]

    assert primeira == segunda


def test_devolve_o_texto_que_vai_para_o_prompt(sessao, gravar):
    (artigo_id,) = gravar(
        Artigo(
            titulo="Reembolso da assinatura",
            conteudo="Devolvemos o valor em até 7 dias.",
            categoria=Categoria.FINANCEIRO,
        )
    )

    (achado,) = buscar_artigos(sessao, "Quero reembolso")

    assert achado.id == artigo_id
    assert achado.titulo == "Reembolso da assinatura"
    assert achado.conteudo == "Devolvemos o valor em até 7 dias."
