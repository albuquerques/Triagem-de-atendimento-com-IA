"""O login visto de ponta a ponta: aberto para entrar, fechado para ver.

Os outros testes desta pasta usam o `cliente_do_painel`, que já entrou. Este usa
os dois clientes lado a lado, porque o que ele prova é justamente a diferença:
o ticket entra **sem login**, o worker o classifica em **outro processo**, e o
painel só o mostra **depois do login**.
"""

from http import HTTPStatus

from app.formatos import StatusTicket

MENSAGEM = "Não consigo baixar a nota fiscal da última cobrança."
ROTAS_DO_PAINEL = (
    "/api/tickets",
    "/api/contagens",
    "/api/indicadores",
    "/api/artigos",
)


def test_entra_sem_login_classifica_em_outro_processo_e_so_aparece_depois_do_login(
    cliente_publico,
    cliente_do_painel,
    worker,
    esperar_status,
    endereco_da_api,
):
    # 1. O formulário público aceita o ticket sem sessão nenhuma. É o canal que
    #    não pode quebrar: pedir login aqui acabaria com ele.
    envio = cliente_publico.post(
        "/api/tickets",
        json={
            "nome": "Cliente fictício",
            "email": "cliente.ficticio@exemplo.com",
            "mensagem": MENSAGEM,
        },
    )
    assert envio.status_code == HTTPStatus.CREATED
    ticket_id = envio.json()["id"]
    # A garantia da v1: o ticket está salvo antes de qualquer chamada à IA, e
    # nenhuma trava nova da v1.4 pode comê-la.
    assert envio.json()["status"] == StatusTicket.PENDENTE

    # 2. Sem sessão, o painel não mostra nada: 401 em toda rota dele.
    for caminho in ROTAS_DO_PAINEL:
        resposta = cliente_publico.get(caminho)
        assert resposta.status_code == HTTPStatus.UNAUTHORIZED, caminho
        assert resposta.headers["Cache-Control"] == "no-store"

    # Nem o detalhe do ticket que o próprio cliente acabou de criar.
    assert (
        cliente_publico.get(f"/api/tickets/{ticket_id}").status_code
        == HTTPStatus.UNAUTHORIZED
    )

    # 3. O worker classifica em outro processo, sem passar pela API.
    worker("sucesso")
    detalhe = esperar_status(ticket_id, StatusTicket.CLASSIFICADO)
    assert detalhe["mensagem"] == MENSAGEM

    # 4. Depois do login, o painel mostra. `cliente_do_painel` entrou pela rota
    #    de verdade, e o cookie dele é o que faz a diferença.
    linhas = cliente_do_painel.get("/api/tickets").json()
    assert [linha["id"] for linha in linhas if linha["id"] == ticket_id] == [ticket_id]

    # 5. E sair volta tudo ao início: o mesmo cookie para de valer.
    assert cliente_do_painel.delete("/api/sessao").status_code == HTTPStatus.NO_CONTENT
    assert cliente_do_painel.get("/api/tickets").status_code == HTTPStatus.UNAUTHORIZED

    # Entrar de novo, para os outros testes da sessão continuarem com sessão.
    entrada = cliente_do_painel.post(
        "/api/sessao",
        json={"usuario": "atendente", "senha": "senha-ficticia-123"},
    )
    assert entrada.status_code == HTTPStatus.OK
