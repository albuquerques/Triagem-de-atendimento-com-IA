"""Indicadores de ponta a ponta: o número sai do caminho real do ticket.

Os testes de `tests/api/test_indicadores.py` montam classificações direto no
banco, que é o certo para cobrir caso de borda. Aqui o caminho é o inteiro: o
ticket entra pelo formulário público, o worker o classifica em outro processo, e
a correção, a resolução e a reabertura passam pela API como passariam pela tela.

É o que prova que a conta usa os mesmos dados que o painel escreve. Uma correção
gravada por um caminho e contada por outro passaria no teste de unidade e
continuaria errada aqui.
"""

from http import HTTPStatus

from app.formatos import Categoria, Prioridade, StatusTicket
from app.ia.falso import RESPOSTA_PADRAO

MENSAGEM = "Minha assinatura foi cobrada duas vezes neste mês."
OUTRA_MENSAGEM = "Esqueci a senha e não consigo entrar."

# O cliente falso responde sempre a mesma classificação, então a correção tem de
# escolher uma categoria diferente da dele para contar como mudança.
OUTRA_CATEGORIA = (
    Categoria.CANCELAMENTO
    if RESPOSTA_PADRAO.categoria != Categoria.CANCELAMENTO
    else Categoria.OUTROS
)


def _indicadores(cliente_do_painel, periodo: int = 30) -> dict:
    resposta = cliente_do_painel.get("/api/indicadores", params={"periodo": periodo})
    assert resposta.status_code == HTTPStatus.OK
    return resposta.json()


def _classificar_a_mao(cliente_do_painel, ticket_id: int, categoria, prioridade) -> None:
    """Corrige pelo mesmo endereço que o detalhe da tela usa."""
    resposta = cliente_do_painel.post(
        f"/api/tickets/{ticket_id}/classificacao",
        json={
            "categoria": categoria,
            "prioridade": prioridade,
            "assunto": "Corrigido pelo atendimento",
            "resposta_sugerida": None,
        },
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text


def test_sem_ticket_no_periodo_responde_vazio_e_nao_falha(cliente_do_painel):
    """O período vazio é resposta legítima, não erro: a tela precisa distinguir."""
    corpo = _indicadores(cliente_do_painel)

    assert corpo["tickets_no_periodo"] == 0
    assert corpo["tempo_ate_resolver"] == {"mediana_segundos": None, "tickets": 0}
    assert corpo["corrigidos_pela_equipe"] == {"tickets": 0, "classificados_pela_ia": 0}
    assert corpo["pendentes"] == 0
    assert corpo["nao_classificados_pela_ia"] == 0
    # As listas vêm completas mesmo sem ticket nenhum: uma categoria que suma da
    # resposta seria lida na tela como falha de carregamento.
    assert [faixa["categoria"] for faixa in corpo["volume_por_categoria"]] == [
        categoria.value for categoria in Categoria
    ]
    assert all(faixa["tickets"] == 0 for faixa in corpo["volume_por_categoria"])
    assert [faixa["prioridade"] for faixa in corpo["volume_por_prioridade"]] == [
        Prioridade.ALTA,
        Prioridade.MEDIA,
        Prioridade.BAIXA,
    ]


def test_o_que_o_worker_classificou_entra_nos_grupos_e_no_volume(
    criar_ticket, cliente_do_painel, worker, esperar_status
):
    """O ticket classificado pelo worker conta como classificado pela IA."""
    ticket_id = criar_ticket(MENSAGEM).json()["id"]

    # Antes de qualquer worker, o ticket existe e está pendente: é a prova de
    # que o grupo `pendentes` não depende de classificação nenhuma.
    pendente = _indicadores(cliente_do_painel)
    assert pendente["tickets_no_periodo"] == 1
    assert pendente["pendentes"] == 1
    assert pendente["corrigidos_pela_equipe"]["classificados_pela_ia"] == 0

    worker("sucesso")
    esperar_status(ticket_id, StatusTicket.CLASSIFICADO)

    corpo = _indicadores(cliente_do_painel)
    assert corpo["tickets_no_periodo"] == 1
    assert corpo["pendentes"] == 0
    assert corpo["corrigidos_pela_equipe"]["classificados_pela_ia"] == 1
    assert corpo["corrigidos_pela_equipe"]["tickets"] == 0
    assert corpo["nao_classificados_pela_ia"] == 0

    volume = {f["categoria"]: f["tickets"] for f in corpo["volume_por_categoria"]}
    assert volume[RESPOSTA_PADRAO.categoria] == 1


def test_correcao_pela_api_conta_uma_vez_e_desfeita_nao_conta(
    criar_ticket, cliente_do_painel, worker, esperar_status
):
    """A correção vem pelo mesmo caminho da tela, e voltar atrás a desfaz."""
    corrigido = criar_ticket(MENSAGEM).json()["id"]
    desfeito = criar_ticket(OUTRA_MENSAGEM).json()["id"]
    worker("sucesso", "sucesso")
    # O cliente falso dá a mesma classificação aos dois, então a ordem em que o
    # worker os pega não muda o resultado.
    for ticket_id in (corrigido, desfeito):
        esperar_status(ticket_id, StatusTicket.CLASSIFICADO)

    # Corrigido de verdade, e duas vezes: conta uma só.
    _classificar_a_mao(cliente_do_painel, corrigido, OUTRA_CATEGORIA, RESPOSTA_PADRAO.prioridade)
    _classificar_a_mao(cliente_do_painel, corrigido, OUTRA_CATEGORIA, Prioridade.BAIXA)

    # O outro muda e volta ao que a IA tinha dito. O estado final é igual, então
    # não houve correção, por mais idas e vindas que tenha havido no caminho.
    _classificar_a_mao(cliente_do_painel, desfeito, OUTRA_CATEGORIA, Prioridade.BAIXA)
    _classificar_a_mao(
        cliente_do_painel, desfeito, RESPOSTA_PADRAO.categoria, RESPOSTA_PADRAO.prioridade
    )

    corpo = _indicadores(cliente_do_painel)

    assert corpo["corrigidos_pela_equipe"] == {"tickets": 1, "classificados_pela_ia": 2}
    # Os dois continuam no total: corrigir não tira o ticket do denominador.
    assert corpo["tickets_no_periodo"] == 2


def test_resolver_e_reabrir_pela_api_mexem_no_tempo_ate_resolver(
    criar_ticket, cliente_do_painel, worker, esperar_status
):
    """O tempo só conta ticket resolvido, e a reabertura o tira da conta."""
    ticket_id = criar_ticket(MENSAGEM).json()["id"]
    worker("sucesso")
    esperar_status(ticket_id, StatusTicket.CLASSIFICADO)

    assert _indicadores(cliente_do_painel)["tempo_ate_resolver"]["tickets"] == 0

    resolver = cliente_do_painel.post(f"/api/tickets/{ticket_id}/resolucao")
    assert resolver.status_code == HTTPStatus.OK, resolver.text
    tempo = _indicadores(cliente_do_painel)["tempo_ate_resolver"]
    assert tempo["tickets"] == 1
    # Nasceu e foi resolvido agora: a mediana é de poucos segundos, e o que
    # importa é que ela existe em vez de vir nula.
    assert tempo["mediana_segundos"] is not None
    assert tempo["mediana_segundos"] >= 0

    reabrir = cliente_do_painel.delete(f"/api/tickets/{ticket_id}/resolucao")
    assert reabrir.status_code == HTTPStatus.OK, reabrir.text
    assert _indicadores(cliente_do_painel)["tempo_ate_resolver"]["tickets"] == 0

    cliente_do_painel.post(f"/api/tickets/{ticket_id}/resolucao")
    assert _indicadores(cliente_do_painel)["tempo_ate_resolver"]["tickets"] == 1


def test_os_tres_grupos_somam_o_total_no_caminho_real(
    criar_ticket, cliente_do_painel, worker, esperar_status
):
    """A soma é contrato: nenhum ticket pode sumir nem ser contado duas vezes.

    Os workers sobem e descem um de cada vez porque, com dois tickets na fila ao
    mesmo tempo, não há como saber qual deles cada roteiro pega. E o último
    ticket só fica pendente de verdade com todo worker fora do ar: um worker sem
    roteiro restante volta a classificar com sucesso.
    """
    classificado = criar_ticket(MENSAGEM).json()["id"]
    primeiro = worker("sucesso")
    esperar_status(classificado, StatusTicket.CLASSIFICADO)
    primeiro.encerrar()

    # A falha da IA acontecendo de verdade: duas respostas fora do formato na
    # mesma reserva encerram a triagem automática.
    em_revisao = criar_ticket(OUTRA_MENSAGEM).json()["id"]
    segundo = worker("invalida", "invalida")
    esperar_status(em_revisao, StatusTicket.REVISAO_MANUAL)
    segundo.encerrar()

    # A equipe classifica à mão o que a IA não deu conta. Ele entra no volume e
    # continua contando como falha da IA: é o caso que o status sozinho perderia.
    _classificar_a_mao(cliente_do_painel, em_revisao, OUTRA_CATEGORIA, Prioridade.ALTA)

    pendente = criar_ticket("Mais uma mensagem qualquer.").json()["id"]
    assert pendente not in (classificado, em_revisao)

    corpo = _indicadores(cliente_do_painel)
    grupos = (
        corpo["corrigidos_pela_equipe"]["classificados_pela_ia"]
        + corpo["pendentes"]
        + corpo["nao_classificados_pela_ia"]
    )

    assert grupos == corpo["tickets_no_periodo"] == 3
    assert corpo["corrigidos_pela_equipe"]["classificados_pela_ia"] == 1
    assert corpo["nao_classificados_pela_ia"] == 1
    assert corpo["pendentes"] == 1

    volume = {f["categoria"]: f["tickets"] for f in corpo["volume_por_categoria"]}
    assert volume[OUTRA_CATEGORIA] >= 1
