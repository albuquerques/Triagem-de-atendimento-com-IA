"""O arquivo versionado das regras iniciais e o comando que as carrega.

Duas coisas precisam valer sempre: o arquivo cobre os assuntos combinados, e a
carga pode rodar quantas vezes for preciso sem duplicar nem desfazer o que foi
editado pelo painel.
"""

import json

import pytest
from sqlalchemy import func, select

from app.conhecimento.busca import buscar_artigos
from app.conhecimento.regras import (
    RegraInvalida,
    carregar_regras,
    ler_regras,
)
from app.db.modelos import Artigo
from app.formatos import (
    CONTEUDO_DE_ARTIGO_MAXIMO,
    TITULO_DE_ARTIGO_MAXIMO,
    Categoria,
)

# Os assuntos que a v1.2 precisa cobrir, com uma mensagem de cliente que deve
# chegar a cada um. A mensagem é o teste de verdade: uma regra que existe mas
# que a busca não encontra não serve para a sugestão de resposta.
ASSUNTOS = {
    "reembolso-de-assinatura": "Quero reembolso do valor que paguei",
    "cobranca-duplicada": "A mensalidade foi cobrada em duplicidade",
    "formas-de-pagamento": "Posso pagar com Pix ou boleto?",
    "comprovante-e-nota-fiscal": "Preciso do comprovante e da nota fiscal",
    "senha-e-bloqueio": "Esqueci a senha e a conta está bloqueada",
    "troca-de-email-ou-telefone": "Quero trocar o e-mail do meu cadastro",
    "cancelamento-da-assinatura": "Gostaria de cancelar a assinatura",
    "pausa-da-assinatura": "Dá para pausar a assinatura por dois meses?",
    "problema-tecnico-no-video": "A aula trava e fica sem som",
    "certificado-de-conclusao": "Terminei o curso e quero o certificado",
    "plano-familia": "Como funciona o plano família?",
    "novos-cursos-e-sugestoes": "Vão lançar cursos novos no catálogo?",
    "telegram-aceita-so-texto": "Mandei uma foto pelo Telegram",
}


@pytest.fixture
def regras():
    return ler_regras()


def test_o_arquivo_tem_de_12_a_15_regras(regras):
    assert 12 <= len(regras) <= 15


def test_cada_regra_cabe_nos_limites_do_banco(regras):
    for regra in regras:
        assert 1 <= len(regra.titulo) <= TITULO_DE_ARTIGO_MAXIMO, regra.chave
        assert 1 <= len(regra.conteudo) <= CONTEUDO_DE_ARTIGO_MAXIMO, regra.chave
        assert regra.categoria is None or isinstance(regra.categoria, Categoria)


def test_o_arquivo_cobre_os_assuntos_combinados(regras):
    assert {regra.chave for regra in regras} == set(ASSUNTOS)


def test_a_regra_do_telegram_diz_que_o_canal_so_recebe_texto(regras):
    (telegram,) = [r for r in regras if r.chave == "telegram-aceita-so-texto"]

    texto = f"{telegram.titulo} {telegram.conteudo}".lower()
    assert "texto" in texto
    for formato in ("foto", "áudio", "arquivo"):
        assert formato in texto


def test_a_carga_grava_as_regras_do_arquivo(sessao, regras):
    resultado = carregar_regras(sessao, regras)
    sessao.flush()

    assert resultado.criadas == [regra.chave for regra in regras]
    assert resultado.mantidas == []
    assert sessao.scalar(select(func.count()).select_from(Artigo)) == len(regras)


def test_todas_as_regras_nascem_ativas(sessao, regras):
    carregar_regras(sessao, regras)
    sessao.flush()

    inativas = sessao.scalars(select(Artigo.chave).where(~Artigo.ativo)).all()
    assert inativas == []


@pytest.mark.parametrize(("chave", "mensagem"), sorted(ASSUNTOS.items()))
def test_a_busca_encontra_cada_assunto_pela_mensagem_do_cliente(
    sessao, regras, chave, mensagem
):
    """Cada assunto tem de ser alcançável pela busca, não só existir na tabela."""
    carregar_regras(sessao, regras)
    sessao.flush()

    achados = buscar_artigos(sessao, mensagem)
    chaves = sessao.scalars(
        select(Artigo.chave).where(Artigo.id.in_([achado.id for achado in achados]))
    ).all()

    assert chave in chaves, f"{mensagem!r} não chegou a `{chave}`: achou {sorted(chaves)}"


def test_rodar_de_novo_nao_duplica(sessao, regras):
    carregar_regras(sessao, regras)
    sessao.flush()

    repetida = carregar_regras(sessao, regras)
    sessao.flush()

    assert repetida.criadas == []
    assert repetida.mantidas == [regra.chave for regra in regras]
    assert sessao.scalar(select(func.count()).select_from(Artigo)) == len(regras)


def test_rodar_de_novo_nao_sobrescreve_o_que_foi_editado(sessao, regras):
    """Depois da primeira carga, quem manda na redação de uma regra é o painel."""
    carregar_regras(sessao, regras)
    sessao.flush()
    editada = sessao.scalar(
        select(Artigo).where(Artigo.chave == "reembolso-de-assinatura")
    )
    editada.titulo = "Reembolso em 15 dias"
    editada.conteudo = "O prazo mudou para 15 dias corridos."
    editada.ativo = False
    sessao.flush()

    carregar_regras(sessao, regras)
    sessao.flush()
    sessao.refresh(editada)

    assert editada.titulo == "Reembolso em 15 dias"
    assert editada.conteudo == "O prazo mudou para 15 dias corridos."
    assert editada.ativo is False


def test_a_carga_nao_adota_artigo_escrito_no_painel(sessao, regras):
    """O artigo do painel não tem chave, então a carga não o confunde com uma regra."""
    sessao.add(Artigo(titulo="Regra da casa", conteudo="Escrita por quem atende."))
    sessao.flush()

    carregar_regras(sessao, regras)
    sessao.flush()

    sem_chave = sessao.scalars(select(Artigo.titulo).where(Artigo.chave.is_(None))).all()
    assert sem_chave == ["Regra da casa"]


@pytest.mark.parametrize(
    ("conteudo", "pedaco"),
    [
        ("[]", "lista de regras"),
        ('{"chave": "a"}', "lista de regras"),
        ('[{"chave": "a", "titulo": "T"}]', "exatamente estes campos"),
        ('[{"chave": " ", "titulo": "T", "conteudo": "C", "categoria": null}]', "branco"),
        (
            '[{"chave": "a", "titulo": "' + "x" * 121 + '", "conteudo": "C",'
            ' "categoria": null}]',
            "título",
        ),
        (
            '[{"chave": "a", "titulo": "T", "conteudo": "' + "x" * 2001 + '",'
            ' "categoria": null}]',
            "conteúdo",
        ),
        (
            '[{"chave": "a", "titulo": "T", "conteudo": "C", "categoria": "nenhuma"}]',
            "categoria",
        ),
    ],
)
def test_arquivo_fora_do_formato_e_recusado(tmp_path, conteudo, pedaco):
    arquivo = tmp_path / "regras.json"
    arquivo.write_text(conteudo, encoding="utf-8")

    with pytest.raises(RegraInvalida, match=pedaco):
        ler_regras(arquivo)


def test_chave_repetida_no_arquivo_e_recusada(tmp_path, regras):
    """Duas regras com a mesma chave fariam a segunda carga ignorar uma delas."""
    arquivo = tmp_path / "regras.json"
    uma = {
        "chave": "igual",
        "titulo": "Primeira",
        "conteudo": "Texto.",
        "categoria": None,
    }
    arquivo.write_text(json.dumps([uma, {**uma, "titulo": "Segunda"}]), encoding="utf-8")

    with pytest.raises(RegraInvalida, match="repetida"):
        ler_regras(arquivo)
