"""Base de conhecimento de ponta a ponta: API, worker e Telegram separados.

As regras são as treze do arquivo versionado, carregadas pelo mesmo caminho de
`python -m app.carregar_regras`. Cada teste confere dois lados da mesma entrega:
o que o worker **levou à IA**, lido do processo do worker, e o que a API mostra
depois no detalhe do ticket. Uma regra pode chegar ao prompt e não ficar gravada,
porque quem diz as que usou é a IA, então separar os dois é o que torna o teste
uma prova e não uma impressão.

As mensagens foram escolhidas pela busca que elas provocam hoje, conferida contra
as regras versionadas: "Esqueci a senha." casa com uma única regra, o que deixa a
desativação visível sem ambiguidade, e "Olá, boa tarde." não casa com nenhuma.
"""

from http import HTTPStatus

from app.formatos import Categoria, OrigemClassificacao, Prioridade, StatusTicket
from app.ia.falso import RESPOSTA_PADRAO

# Casa com três regras, e a primeira é a da cobrança duplicada.
COBRANCA_DUPLICADA = "Fui cobrada duas vezes da mensalidade deste mês."
# Casa com uma única regra, a da senha e do bloqueio.
SENHA = "Esqueci a senha."
# Só palavras vazias para a busca textual em português: nenhuma regra.
SEM_RELACAO = "Olá, boa tarde."

TITULO_DA_COBRANCA = "Cobrança duplicada: conferência antes do estorno"
TITULO_DA_SENHA = "Senha esquecida e conta bloqueada por tentativas"


def _classificar_com_worker(criar_ticket, worker, esperar_status, mensagem: str):
    """Envia a mensagem, sobe um worker e espera o ticket ficar classificado."""
    resposta = criar_ticket(mensagem)
    assert resposta.status_code == HTTPStatus.CREATED
    ticket_id = resposta.json()["id"]

    processo = worker("sucesso")
    esperar_status(ticket_id, StatusTicket.CLASSIFICADO)
    return ticket_id, processo


def test_a_regra_da_mensagem_chega_a_ia_e_aparece_no_detalhe(
    base_de_conhecimento, criar_ticket, worker, esperar_status, regras_do_detalhe
):
    """O worker busca, entrega as regras à IA e grava a que ela disse ter usado."""
    ticket_id, processo = _classificar_com_worker(
        criar_ticket, worker, esperar_status, COBRANCA_DUPLICADA
    )

    # O que chegou à IA: as três regras da busca, a da cobrança na frente.
    entregues = processo.regras_entregues()
    assert len(entregues) == 1
    assert len(entregues[0]) == 3
    assert entregues[0][0] == TITULO_DA_COBRANCA

    # O que ficou gravado: só a regra que a IA declarou ter usado.
    regras = regras_do_detalhe(ticket_id)
    assert [regra["titulo"] for regra in regras] == [TITULO_DA_COBRANCA]
    assert regras[0]["artigo_id"] == base_de_conhecimento.id("cobranca-duplicada")

    titulo, conteudo = base_de_conhecimento.texto("cobranca-duplicada")
    assert regras[0]["titulo"] == titulo
    assert regras[0]["conteudo"] == conteudo


def test_a_regra_desativada_nao_e_oferecida_e_continua_na_base(
    base_de_conhecimento,
    cliente_do_painel,
    criar_ticket,
    worker,
    esperar_status,
    regras_do_detalhe,
):
    """Desativar tira a regra do prompt sem apagá-la: não existe exclusão."""
    artigo_id = base_de_conhecimento.id("senha-e-bloqueio")
    desativacao = cliente_do_painel.delete(f"/api/artigos/{artigo_id}/ativacao")
    assert desativacao.status_code == HTTPStatus.OK
    assert desativacao.json()["ativo"] is False

    ticket_id, processo = _classificar_com_worker(
        criar_ticket, worker, esperar_status, SENHA
    )

    # A única regra que casava com a mensagem está desativada, então a chamada
    # aconteceu sem regra nenhuma e a classificação saiu do mesmo jeito.
    assert processo.regras_entregues() == [[]]
    assert regras_do_detalhe(ticket_id) == []

    # E a regra continua na base, inteira, só que fora de circulação.
    artigo = cliente_do_painel.get(f"/api/artigos/{artigo_id}").json()
    assert artigo["ativo"] is False
    assert artigo["titulo"] == TITULO_DA_SENHA

    inativos = cliente_do_painel.get("/api/artigos", params={"ativo": False}).json()
    assert artigo_id in [item["id"] for item in inativos]


def test_a_regra_volta_a_ser_oferecida_depois_de_reativada(
    base_de_conhecimento, cliente_do_painel, criar_ticket, worker, esperar_status
):
    """A desativação é reversível: reativar devolve a regra à busca."""
    artigo_id = base_de_conhecimento.id("senha-e-bloqueio")
    assert cliente_do_painel.delete(f"/api/artigos/{artigo_id}/ativacao").status_code == (
        HTTPStatus.OK
    )
    assert cliente_do_painel.post(f"/api/artigos/{artigo_id}/ativacao").status_code == (
        HTTPStatus.OK
    )

    _, processo = _classificar_com_worker(criar_ticket, worker, esperar_status, SENHA)

    assert processo.regras_entregues() == [[TITULO_DA_SENHA]]


def test_editar_a_regra_nao_muda_o_ticket_ja_classificado(
    base_de_conhecimento,
    cliente_do_painel,
    criar_ticket,
    worker,
    esperar_status,
    regras_do_detalhe,
):
    """O detalhe mostra o texto da época, não a redação de hoje."""
    ticket_id, _ = _classificar_com_worker(
        criar_ticket, worker, esperar_status, COBRANCA_DUPLICADA
    )
    antes = regras_do_detalhe(ticket_id)
    assert [regra["titulo"] for regra in antes] == [TITULO_DA_COBRANCA]

    artigo_id = base_de_conhecimento.id("cobranca-duplicada")
    atual = cliente_do_painel.get(f"/api/artigos/{artigo_id}").json()
    edicao = cliente_do_painel.put(
        f"/api/artigos/{artigo_id}",
        json={
            "titulo": "Cobrança duplicada: estorno automático em 2 dias úteis",
            "conteudo": "Texto reescrito depois que o ticket já estava classificado.",
            "categoria": atual["categoria"],
        },
    )
    assert edicao.status_code == HTTPStatus.OK

    # A regra de hoje mudou...
    depois_do_artigo = cliente_do_painel.get(f"/api/artigos/{artigo_id}").json()
    assert depois_do_artigo["titulo"] == edicao.json()["titulo"]
    assert depois_do_artigo["conteudo"] != atual["conteudo"]

    # ...e o ticket antigo continua mostrando o texto que a IA leu na época.
    depois = regras_do_detalhe(ticket_id)
    assert depois == antes
    assert depois[0]["artigo_id"] == artigo_id


def test_mensagem_sem_relacao_e_classificada_sem_nenhuma_regra(
    base_de_conhecimento, criar_ticket, worker, esperar_status, cliente_do_painel
):
    """Sem regra aplicável, a classificação segue normalmente."""
    ticket_id, processo = _classificar_com_worker(
        criar_ticket, worker, esperar_status, SEM_RELACAO
    )

    # A chamada aconteceu e levou lista vazia, que é diferente de não acontecer.
    assert processo.regras_entregues() == [[]]

    detalhe = cliente_do_painel.get(f"/api/tickets/{ticket_id}").json()
    classificacao = detalhe["classificacao"]
    assert classificacao["regras"] == []
    assert classificacao["origem"] == OrigemClassificacao.IA
    assert classificacao["categoria"] == RESPOSTA_PADRAO.categoria
    assert classificacao["prioridade"] == RESPOSTA_PADRAO.prioridade
    assert classificacao["resposta_sugerida"] == RESPOSTA_PADRAO.resposta_sugerida
    assert detalhe["status"] == StatusTicket.CLASSIFICADO


def test_a_correcao_manual_que_conserva_a_sugestao_mantem_as_regras(
    base_de_conhecimento,
    cliente_do_painel,
    criar_ticket,
    worker,
    esperar_status,
    regras_do_detalhe,
):
    """Corrigir só a categoria não apaga a procedência da resposta.

    A sugestão continua palavra por palavra a que nasceu daquelas regras, então
    dizer que nenhuma regra foi usada seria falso.
    """
    ticket_id, _ = _classificar_com_worker(
        criar_ticket, worker, esperar_status, COBRANCA_DUPLICADA
    )
    antes = regras_do_detalhe(ticket_id)
    assert antes

    correcao = cliente_do_painel.post(
        f"/api/tickets/{ticket_id}/classificacao",
        json={
            "categoria": Categoria.FINANCEIRO,
            "prioridade": Prioridade.ALTA,
            "assunto": RESPOSTA_PADRAO.assunto,
            "resposta_sugerida": RESPOSTA_PADRAO.resposta_sugerida,
        },
    )
    assert correcao.status_code == HTTPStatus.CREATED

    detalhe = cliente_do_painel.get(f"/api/tickets/{ticket_id}").json()
    assert detalhe["classificacao"]["origem"] == OrigemClassificacao.MANUAL
    assert detalhe["classificacao"]["categoria"] == Categoria.FINANCEIRO
    assert detalhe["classificacao"]["regras"] == antes


def test_o_ticket_do_telegram_chega_a_ia_com_a_regra(
    base_de_conhecimento,
    telegram,
    telegram_falso,
    esperar_ticket_do_chat,
    worker,
    esperar_status,
    regras_do_detalhe,
    registros,
):
    """Pelo Telegram funciona igual: o canal muda, a base de conhecimento não."""
    chat = 77202
    telegram_falso.receber_do_cliente(COBRANCA_DUPLICADA, chat=chat)
    telegram()
    ticket_id = esperar_ticket_do_chat(chat)

    # O ticket do Telegram nasce adiado em 15 s para esperar a continuação do
    # cliente. O teste adianta esse relógio em vez de esperá-lo, como as outras
    # suítes fazem com o prazo da reserva.
    registros.vencer_reserva(ticket_id, tentativas=0)
    processo = worker("sucesso")
    detalhe = esperar_status(ticket_id, StatusTicket.CLASSIFICADO)
    assert detalhe["canal"] == "telegram"

    entregues = processo.regras_entregues()
    assert len(entregues) == 1
    assert entregues[0][0] == TITULO_DA_COBRANCA

    regras = regras_do_detalhe(ticket_id)
    assert [regra["titulo"] for regra in regras] == [TITULO_DA_COBRANCA]
    assert regras[0]["artigo_id"] == base_de_conhecimento.id("cobranca-duplicada")
