from datetime import datetime

import pytest
from sqlalchemy import func, select

from app.api.esquemas import EMAIL_MAXIMO, MENSAGEM_MAXIMA, NOME_MAXIMO
from app.db.modelos import Classificacao, TentativaIA, Ticket
from app.formatos import StatusTicket
from app.ia.contrato import APIIndisponivel
from app.ia.falso import ClienteIAFalso

ENVIO = {
    "nome": "Ana Souza",
    "email": "ana@exemplo.com",
    "mensagem": "Minha fatura veio com valor errado.",
}


def email_com(tamanho: int) -> str:
    """Endereço válido com o tamanho pedido.

    A parte local vai até 64 caracteres e cada rótulo do domínio até 63, então um
    endereço longo precisa de vários rótulos.
    """
    local = "a" * 64
    restante = tamanho - len(local) - len("@")
    rotulos = []
    while restante > 0:
        atual = min(60, restante)
        rotulos.append("b" * atual)
        restante -= atual + len(".")
    return f"{local}@{'.'.join(rotulos)}"


def contar(sessao, modelo) -> int:
    return sessao.scalar(select(func.count()).select_from(modelo))


def tickets_gravados(sessao) -> list[Ticket]:
    return list(sessao.scalars(select(Ticket).order_by(Ticket.id)))


def test_envio_valido_grava_o_ticket_como_pendente(app_da_api, enviar, sessao):
    antes = sessao.scalar(select(func.now()))

    resposta = enviar(app_da_api, "/api/tickets", json=ENVIO)

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["status"] == StatusTicket.PENDENTE
    assert isinstance(corpo["id"], int)
    assert datetime.fromisoformat(corpo["criado_em"]) >= antes
    assert datetime.fromisoformat(corpo["criado_em"]) <= sessao.scalar(
        select(func.clock_timestamp())
    )

    (ticket,) = tickets_gravados(sessao)
    assert ticket.id == corpo["id"]
    assert (ticket.nome, ticket.email, ticket.mensagem) == (
        ENVIO["nome"],
        ENVIO["email"],
        ENVIO["mensagem"],
    )
    assert ticket.status == StatusTicket.PENDENTE
    assert ticket.tentativas == 0


def test_a_confirmacao_nao_chama_a_ia(app_da_api, enviar, sessao, monkeypatch):
    """O worker classifica depois, então a IA indisponível não impede o envio."""

    def explodir(self, mensagem: str, *, timeout_segundos: float):
        raise APIIndisponivel("A IA não deve ser chamada pela API.")

    monkeypatch.setattr(ClienteIAFalso, "classificar", explodir)

    resposta = enviar(app_da_api, "/api/tickets", json=ENVIO)

    assert resposta.status_code == 201
    assert contar(sessao, TentativaIA) == 0
    assert contar(sessao, Classificacao) == 0


def test_o_ticket_fica_elegivel_para_a_fila_do_worker(app_da_api, enviar, sessao):
    enviar(app_da_api, "/api/tickets", json=ENVIO)

    (ticket,) = tickets_gravados(sessao)
    assert ticket.proxima_tentativa_em <= sessao.scalar(select(func.clock_timestamp()))


def test_espaco_em_volta_dos_campos_e_descartado(app_da_api, enviar, sessao):
    resposta = enviar(
        app_da_api,
        "/api/tickets",
        json={
            "nome": "  Ana Souza \n",
            "email": "  Ana@Exemplo.com  ",
            "mensagem": "  Minha fatura veio com valor errado.  ",
        },
    )

    assert resposta.status_code == 201
    (ticket,) = tickets_gravados(sessao)
    assert ticket.nome == "Ana Souza"
    assert ticket.email == "Ana@exemplo.com"
    assert ticket.mensagem == "Minha fatura veio com valor errado."


def test_aceita_os_campos_no_tamanho_maximo(app_da_api, enviar, sessao):
    resposta = enviar(
        app_da_api,
        "/api/tickets",
        json={
            "nome": "n" * NOME_MAXIMO,
            "email": email_com(EMAIL_MAXIMO),
            "mensagem": "m" * MENSAGEM_MAXIMA,
        },
    )

    assert resposta.status_code == 201
    (ticket,) = tickets_gravados(sessao)
    assert len(ticket.nome) == NOME_MAXIMO
    assert len(ticket.email) == EMAIL_MAXIMO
    assert len(ticket.mensagem) == MENSAGEM_MAXIMA


def test_o_limite_conta_pontos_de_codigo(app_da_api, enviar, sessao):
    """A tela conta do mesmo jeito: um emoji é um caractere dos dois lados."""
    no_limite = "m" * (MENSAGEM_MAXIMA - 1) + "\N{SLIGHTLY SMILING FACE}"

    aceito = enviar(app_da_api, "/api/tickets", json={**ENVIO, "mensagem": no_limite})
    recusado = enviar(
        app_da_api, "/api/tickets", json={**ENVIO, "mensagem": f"m{no_limite}"}
    )

    assert aceito.status_code == 201
    assert recusado.status_code == 422
    assert recusado.json()["erros"] == [
        {"campo": "mensagem", "mensagem": f"Use no máximo {MENSAGEM_MAXIMA} caracteres."}
    ]
    (ticket,) = tickets_gravados(sessao)
    assert ticket.mensagem == no_limite


@pytest.mark.parametrize(
    ("alteracao", "campo", "mensagem"),
    [
        pytest.param(
            {"nome": None},
            "nome",
            "Informe o seu nome.",
            id="nome ausente",
        ),
        pytest.param(
            {"nome": "   "},
            "nome",
            "Informe o seu nome.",
            id="nome em branco",
        ),
        pytest.param(
            {"nome": "n" * (NOME_MAXIMO + 1)},
            "nome",
            f"Use no máximo {NOME_MAXIMO} caracteres.",
            id="nome longo demais",
        ),
        pytest.param(
            {"email": None},
            "email",
            "Informe o seu e-mail.",
            id="e-mail ausente",
        ),
        pytest.param(
            {"email": "ana"},
            "email",
            "Informe um e-mail válido, como nome@exemplo.com.",
            id="e-mail sem arroba",
        ),
        pytest.param(
            {"email": email_com(EMAIL_MAXIMO + 1)},
            "email",
            f"Use no máximo {EMAIL_MAXIMO} caracteres.",
            id="e-mail longo demais",
        ),
        pytest.param(
            {"mensagem": None},
            "mensagem",
            "Escreva a sua mensagem.",
            id="mensagem ausente",
        ),
        pytest.param(
            {"mensagem": "   "},
            "mensagem",
            "Escreva a sua mensagem.",
            id="mensagem em branco",
        ),
        pytest.param(
            {"mensagem": "m" * (MENSAGEM_MAXIMA + 1)},
            "mensagem",
            f"Use no máximo {MENSAGEM_MAXIMA} caracteres.",
            id="mensagem longa demais",
        ),
    ],
)
def test_erros_de_validacao_vem_por_campo(
    app_da_api, enviar, sessao, alteracao, campo, mensagem
):
    corpo = {chave: valor for chave, valor in {**ENVIO, **alteracao}.items() if valor}

    resposta = enviar(app_da_api, "/api/tickets", json=corpo)

    assert resposta.status_code == 422
    assert resposta.json()["erros"] == [{"campo": campo, "mensagem": mensagem}]
    assert tickets_gravados(sessao) == []


def test_reune_os_erros_de_todos_os_campos(app_da_api, enviar, sessao):
    resposta = enviar(app_da_api, "/api/tickets", json={})

    assert resposta.status_code == 422
    corpo = resposta.json()
    assert corpo["detail"] == "Confira os dados do formulário."
    assert [erro["campo"] for erro in corpo["erros"]] == ["nome", "email", "mensagem"]
    assert tickets_gravados(sessao) == []


def test_recusa_campos_fora_do_formulario(app_da_api, enviar, sessao):
    resposta = enviar(
        app_da_api, "/api/tickets", json={**ENVIO, "status": "classificado"}
    )

    assert resposta.status_code == 422
    assert resposta.json()["erros"] == [
        {"campo": "status", "mensagem": "Campo não esperado neste envio."}
    ]
    assert tickets_gravados(sessao) == []


def test_corpo_que_nao_e_json_tambem_responde_em_json(app_da_api, enviar, sessao):
    resposta = enviar(
        app_da_api,
        "/api/tickets",
        content="nao e json",
        headers={"Content-Type": "application/json"},
    )

    assert resposta.status_code == 422
    assert resposta.json()["detail"] == "Confira os dados do formulário."
    assert tickets_gravados(sessao) == []


@pytest.mark.parametrize("campo", ["nome", "email", "mensagem"])
def test_caractere_nulo_e_recusado_com_422(app_da_api, enviar, sessao, campo):
    """O PostgreSQL recusa o byte nulo em `text`: barrar na validação evita o 500."""
    resposta = enviar(
        app_da_api, "/api/tickets", json={**ENVIO, campo: f"{ENVIO[campo]}\x00"}
    )

    assert resposta.status_code == 422
    assert resposta.json()["erros"] == [
        {
            "campo": campo,
            "mensagem": "Esse texto tem um caractere inválido. Apague e digite de novo.",
        }
    ]
    assert tickets_gravados(sessao) == []


def test_caractere_nulo_sozinho_tambem_e_recusado(app_da_api, enviar, sessao):
    """O byte nulo não é espaço, então sobra no campo depois do strip."""
    resposta = enviar(app_da_api, "/api/tickets", json={**ENVIO, "mensagem": "\x00"})

    assert resposta.status_code == 422
    assert tickets_gravados(sessao) == []
