"""Contadores: dois baldes no login, limpeza por tipo e tentativas simultâneas.

Dois destes testes guardam defeitos que já aconteceram. O da limpeza por tipo
guarda uma falha de login apagando os tickets do formulário, porque a limpeza
usava a janela de quem escrevia para julgar a linha de quem não escrevia. O das
tentativas simultâneas guarda doze logins passando por um limite de cinco,
porque conferir, derivar a senha e só então registrar deixava as doze lerem o
contador antes de a primeira escrever — esse roda com PostgreSQL e concorrência
de verdade, em conexões separadas, que é a única forma de ele falhar quando a
trava não estiver lá.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier, Lock

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.autenticacao.limites import (
    Bloqueio,
    Tentativa,
    descartar,
    hash_do_endereco,
    normalizar_endereco,
    reservar_tentativa_de_formulario,
    reservar_tentativa_de_login,
)
from app.db.modelos import LimiteDeAcesso
from app.formatos import TipoDeLimite

AGORA = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
JANELA = 15
JANELA_FORMULARIO = 60
TETO_USUARIO_IP = 5
TETO_IP = 20
TETO_FORMULARIO = 5
SIMULTANEAS = 12
NOME = "atendente.ficticia"
ENDERECO = "203.0.113.10"
OUTRO = "203.0.113.11"


def _tentar(sessao, *, usuario=NOME, endereco=ENDERECO, agora=AGORA):
    return reservar_tentativa_de_login(
        sessao,
        usuario=usuario,
        endereco=endereco,
        teto_usuario_ip=TETO_USUARIO_IP,
        teto_ip=TETO_IP,
        janela_minutos=JANELA,
        agora=agora,
    )


def _falhar(sessao, vezes, *, usuario=NOME, endereco=ENDERECO, agora=AGORA):
    """Tentativas que erraram a senha: ficam registradas, ninguém as descarta."""
    for passo in range(vezes):
        resultado = _tentar(
            sessao,
            usuario=usuario,
            endereco=endereco,
            agora=agora + timedelta(seconds=passo),
        )
        assert isinstance(resultado, Tentativa)


def _formulario(sessao, *, endereco=ENDERECO, agora=AGORA):
    return reservar_tentativa_de_formulario(
        sessao,
        endereco=endereco,
        teto=TETO_FORMULARIO,
        janela_minutos=JANELA_FORMULARIO,
        agora=agora,
    )


def test_o_par_usuario_e_ip_recusa_na_sexta_falha(sessao):
    _falhar(sessao, 4)
    assert isinstance(_tentar(sessao, agora=AGORA + timedelta(seconds=9)), Tentativa)

    bloqueio = _tentar(sessao, agora=AGORA + timedelta(seconds=11))
    assert isinstance(bloqueio, Bloqueio)
    assert bloqueio.tipo is TipoDeLimite.LOGIN_USUARIO_IP
    assert bloqueio.espera_segundos > 0


def test_o_ip_sozinho_recusa_na_vigesima_falha(sessao):
    """Vinte falhas espalhadas por nomes diferentes, nenhum chegando a cinco."""
    for numero in range(19):
        _falhar(
            sessao,
            1,
            usuario=f"nome-{numero}",
            agora=AGORA + timedelta(seconds=numero),
        )
    novo = _tentar(sessao, usuario="nome-19", agora=AGORA + timedelta(seconds=20))
    assert isinstance(novo, Tentativa)

    bloqueio = _tentar(sessao, usuario="nome-novo", agora=AGORA + timedelta(seconds=21))
    assert isinstance(bloqueio, Bloqueio)
    assert bloqueio.tipo is TipoDeLimite.LOGIN_IP


def test_nao_existe_contador_so_por_usuario(sessao):
    """Cinco falhas de um IP não podem travar o dono vindo de outro endereço."""
    _falhar(sessao, 5)

    assert isinstance(_tentar(sessao, agora=AGORA + timedelta(seconds=10)), Bloqueio)
    # O mesmo nome, de outro endereço, continua podendo entrar.
    de_outro_lugar = _tentar(
        sessao, endereco=OUTRO, agora=AGORA + timedelta(seconds=10)
    )
    assert isinstance(de_outro_lugar, Tentativa)


def test_as_linhas_sao_apagadas_depois_da_janela(sessao):
    _falhar(sessao, 5)
    assert isinstance(_tentar(sessao, agora=AGORA + timedelta(seconds=10)), Bloqueio)

    # A limpeza acontece na mesma escrita que acrescenta a próxima linha.
    depois = AGORA + timedelta(minutes=JANELA, seconds=30)
    _falhar(sessao, 1, usuario="outro", endereco=OUTRO, agora=depois)

    antigas = sessao.scalars(
        select(LimiteDeAcesso).where(LimiteDeAcesso.criado_em < depois)
    ).all()
    assert antigas == []
    # E a contagem volta a zero: o mesmo par tenta de novo.
    assert isinstance(_tentar(sessao, agora=depois), Tentativa)


def test_a_limpeza_respeita_o_tipo(sessao):
    """Uma falha de login não pode esvaziar o balde do formulário.

    As janelas são diferentes — 15 minutos no login, 60 no formulário. Apagar as
    linhas de todos os tipos usando a janela do tipo da vez devolvia o balde
    cheio a um endereço bloqueado: bastava uma senha errada para o mesmo IP
    voltar a despejar ticket.
    """
    for passo in range(TETO_FORMULARIO):
        resultado = _formulario(sessao, agora=AGORA + timedelta(seconds=passo))
        assert isinstance(resultado, Tentativa)
    assert isinstance(
        _formulario(sessao, agora=AGORA + timedelta(seconds=10)), Bloqueio
    )

    # Vinte minutos depois: fora da janela do login, dentro da do formulário.
    depois = AGORA + timedelta(minutes=20)
    _falhar(sessao, 1, agora=depois)

    ainda_barrado = _formulario(sessao, agora=depois + timedelta(seconds=1))
    assert isinstance(ainda_barrado, Bloqueio)
    assert ainda_barrado.tipo is TipoDeLimite.FORMULARIO_IP
    do_formulario = sessao.scalars(
        select(LimiteDeAcesso).where(LimiteDeAcesso.tipo == TipoDeLimite.FORMULARIO_IP)
    ).all()
    assert len(do_formulario) == TETO_FORMULARIO


def test_a_tentativa_barrada_nao_engorda_o_contador(sessao):
    """Senão o limite se renovaria sozinho a cada batida na porta."""
    _falhar(sessao, 5)
    antes = sessao.scalar(select(func.count()).select_from(LimiteDeAcesso))

    assert isinstance(_tentar(sessao, agora=AGORA + timedelta(seconds=10)), Bloqueio)

    assert sessao.scalar(select(func.count()).select_from(LimiteDeAcesso)) == antes


def test_a_senha_certa_tira_a_tentativa_da_contagem(sessao):
    """Quatro erros e um acerto não somam cinco falhas."""
    _falhar(sessao, 4)

    tentativa = _tentar(sessao, agora=AGORA + timedelta(seconds=5))
    assert isinstance(tentativa, Tentativa)
    # Uma linha no par usuário + IP e outra no balde do endereço.
    assert descartar(sessao, tentativa) == 2
    sessao.flush()

    assert isinstance(_tentar(sessao, agora=AGORA + timedelta(seconds=6)), Tentativa)


def test_o_endereco_e_gravado_em_hash(sessao):
    _falhar(sessao, 1)

    linhas = sessao.scalars(select(LimiteDeAcesso)).all()
    assert linhas
    for linha in linhas:
        assert linha.endereco_hash == hash_do_endereco(ENDERECO)
        assert ENDERECO not in linha.endereco_hash
        for coluna in LimiteDeAcesso.__table__.columns:
            assert str(getattr(linha, coluna.name)) != ENDERECO


def test_ipv6_conta_por_64(sessao):
    """Um provedor entrega um /64 por cliente; contar por endereço não limitaria."""
    primeiro = "2001:db8:abcd:1234::1"
    irmao = "2001:db8:abcd:1234:ffff:ffff:ffff:ffff"
    vizinho = "2001:db8:abcd:9999::1"

    assert normalizar_endereco(primeiro) == normalizar_endereco(irmao)
    assert normalizar_endereco(primeiro) != normalizar_endereco(vizinho)

    _falhar(sessao, 3, endereco=primeiro)
    _falhar(sessao, 2, endereco=irmao, agora=AGORA + timedelta(seconds=5))

    # Cinco falhas no mesmo /64, ainda que de endereços diferentes.
    bloqueio = _tentar(sessao, endereco=primeiro, agora=AGORA + timedelta(seconds=10))
    assert isinstance(bloqueio, Bloqueio)
    # Outro /64 tem balde próprio.
    do_vizinho = _tentar(sessao, endereco=vizinho, agora=AGORA + timedelta(seconds=10))
    assert isinstance(do_vizinho, Tentativa)


def test_ipv4_mapeado_em_ipv6_conta_como_o_ipv4_que_e(sessao):
    """Um soquete de pilha dupla entrega todo cliente IPv4 como `::ffff:a.b.c.d`.

    Tratar isso como IPv6 jogava **todos** os endereços mapeados no mesmo
    `::/64`: o mesmo cliente ganhava um segundo balde conforme a forma que
    chegasse, e clientes sem relação nenhuma passavam a dividir o balde do
    limite por IP — vinte falhas de um trancariam todos os outros.
    """
    mapeado = "::ffff:203.0.113.10"
    hexadecimal = "::ffff:cb00:710a"
    outro_mapeado = "::ffff:198.51.100.7"

    # O mesmo endereço, escrito de três jeitos, é um balde só.
    assert normalizar_endereco(mapeado) == "203.0.113.10"
    assert hash_do_endereco(mapeado) == hash_do_endereco(ENDERECO)
    assert hash_do_endereco(hexadecimal) == hash_do_endereco(ENDERECO)

    # E dois clientes diferentes continuam com baldes diferentes.
    assert hash_do_endereco(outro_mapeado) != hash_do_endereco(mapeado)

    # Cinco falhas na forma mapeada barram a forma crua: é o mesmo cliente.
    _falhar(sessao, 5, endereco=mapeado)
    assert isinstance(_tentar(sessao, agora=AGORA + timedelta(seconds=10)), Bloqueio)


def test_um_cliente_mapeado_nao_tranca_os_outros(sessao):
    """O estrago maior era este: um balde compartilhado por todo mundo."""
    vinte_falhas = 20
    for numero in range(vinte_falhas):
        _falhar(
            sessao,
            1,
            usuario=f"nome-{numero}",
            endereco="::ffff:203.0.113.10",
            agora=AGORA + timedelta(seconds=numero),
        )

    # O IP que falhou está barrado...
    barrado = _tentar(
        sessao, endereco="::ffff:203.0.113.10", agora=AGORA + timedelta(seconds=30)
    )
    assert isinstance(barrado, Bloqueio)

    # ...e outro cliente IPv4, mapeado igual, segue entrando.
    vizinho = _tentar(
        sessao, endereco="::ffff:198.51.100.7", agora=AGORA + timedelta(seconds=30)
    )
    assert isinstance(vizinho, Tentativa)


def test_ipv4_conta_pelo_endereco_inteiro(sessao):
    assert normalizar_endereco("203.0.113.10") == "203.0.113.10"
    assert normalizar_endereco(" 203.0.113.10 ") == "203.0.113.10"
    assert normalizar_endereco("203.0.113.10") != normalizar_endereco("203.0.113.11")


def test_endereco_ilegivel_cai_em_um_balde_em_vez_de_escapar(sessao):
    """Quem manda lixo no cabeçalho não pode ficar sem limite."""
    assert normalizar_endereco("nao-e-um-ip").startswith("invalido:")

    _falhar(sessao, 5, endereco="nao-e-um-ip")

    barrado = _tentar(
        sessao, endereco="nao-e-um-ip", agora=AGORA + timedelta(seconds=10)
    )
    assert isinstance(barrado, Bloqueio)


def test_o_formulario_tem_balde_proprio(sessao):
    """O limite do formulário não se soma ao do login nem o contrário."""
    _falhar(sessao, 5)

    assert isinstance(_formulario(sessao), Tentativa)

    for passo in range(1, TETO_FORMULARIO):
        assert isinstance(
            _formulario(sessao, agora=AGORA + timedelta(seconds=passo)), Tentativa
        )

    bloqueio = _formulario(sessao, agora=AGORA + timedelta(seconds=6))
    assert isinstance(bloqueio, Bloqueio)
    assert bloqueio.tipo is TipoDeLimite.FORMULARIO_IP
    assert bloqueio.espera_segundos > 0


@pytest.mark.parametrize("tipo", list(TipoDeLimite))
def test_o_banco_aceita_todos_os_tipos(sessao, tipo):
    sessao.add(
        LimiteDeAcesso(
            tipo=tipo,
            endereco_hash=hash_do_endereco(ENDERECO),
            usuario=None,
            criado_em=AGORA,
        )
    )
    sessao.flush()

    gravado = sessao.scalars(
        select(LimiteDeAcesso).where(LimiteDeAcesso.tipo == tipo)
    ).one()
    assert gravado.tipo is tipo


def _apagar_do_endereco(engine, endereco):
    with Session(engine) as sessao:
        sessao.execute(
            delete(LimiteDeAcesso).where(
                LimiteDeAcesso.endereco_hash == hash_do_endereco(endereco)
            )
        )
        sessao.commit()


def test_tentativas_simultaneas_nao_furam_o_limite(banco_teste):
    """Doze logins ao mesmo tempo, com limite de cinco: só cinco passam.

    Em conexões separadas e com escrita de verdade, que é o que o `sessao` dos
    outros testes não tem: lá tudo vive numa transação só, e uma corrida entre
    transações não teria como aparecer. As doze partem juntas de uma barreira.
    """
    endereco = "203.0.113.77"
    _apagar_do_endereco(banco_teste, endereco)
    largada = Barrier(SIMULTANEAS, timeout=60)
    resultados = []
    trava = Lock()

    def tentar():
        largada.wait()
        with Session(banco_teste) as sessao:
            resultado = reservar_tentativa_de_login(
                sessao,
                usuario=NOME,
                endereco=endereco,
                teto_usuario_ip=TETO_USUARIO_IP,
                teto_ip=TETO_IP,
                janela_minutos=JANELA,
            )
        with trava:
            resultados.append(resultado)

    try:
        with ThreadPoolExecutor(max_workers=SIMULTANEAS) as executor:
            pedidos = [executor.submit(tentar) for _ in range(SIMULTANEAS)]
            for pedido in pedidos:
                pedido.result(timeout=120)

        passaram = [item for item in resultados if isinstance(item, Tentativa)]
        barrados = [item for item in resultados if isinstance(item, Bloqueio)]
        assert len(passaram) == TETO_USUARIO_IP
        assert len(barrados) == SIMULTANEAS - TETO_USUARIO_IP
        assert all(item.tipo is TipoDeLimite.LOGIN_USUARIO_IP for item in barrados)

        # E o que ficou gravado são exatamente as cinco que passaram, nos dois
        # baldes: nenhuma tentativa barrada deixou linha para trás.
        with Session(banco_teste) as conferencia:
            gravadas = conferencia.scalar(
                select(func.count())
                .select_from(LimiteDeAcesso)
                .where(LimiteDeAcesso.endereco_hash == hash_do_endereco(endereco))
            )
        assert gravadas == TETO_USUARIO_IP * 2
    finally:
        _apagar_do_endereco(banco_teste, endereco)
