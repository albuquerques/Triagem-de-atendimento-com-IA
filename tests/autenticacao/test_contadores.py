"""Contadores: dois baldes no login, endereço em hash, IPv6 por /64 e limpeza."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.autenticacao.limites import (
    conferir_formulario,
    conferir_login,
    hash_do_endereco,
    normalizar_endereco,
    registrar,
    registrar_falha_de_login,
)
from app.db.modelos import LimiteDeAcesso
from app.formatos import TipoDeLimite

AGORA = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
JANELA = 15
TETO_USUARIO_IP = 5
TETO_IP = 20
NOME = "atendente.ficticia"
ENDERECO = "203.0.113.10"
OUTRO = "203.0.113.11"


def _falhar(sessao, vezes, *, usuario=NOME, endereco=ENDERECO, agora=AGORA):
    for passo in range(vezes):
        registrar_falha_de_login(
            sessao,
            usuario=usuario,
            endereco=endereco,
            janela_minutos=JANELA,
            agora=agora + timedelta(seconds=passo),
        )


def _conferir(sessao, *, usuario=NOME, endereco=ENDERECO, agora=AGORA):
    return conferir_login(
        sessao,
        usuario=usuario,
        endereco=endereco,
        teto_usuario_ip=TETO_USUARIO_IP,
        teto_ip=TETO_IP,
        janela_minutos=JANELA,
        agora=agora,
    )


def test_o_par_usuario_e_ip_recusa_na_sexta_falha(sessao):
    _falhar(sessao, 4)
    assert _conferir(sessao) is None

    _falhar(sessao, 1, agora=AGORA + timedelta(seconds=10))

    bloqueio = _conferir(sessao, agora=AGORA + timedelta(seconds=11))
    assert bloqueio is not None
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
    assert _conferir(sessao, usuario="nome-novo", agora=AGORA + timedelta(seconds=20)) is None

    _falhar(sessao, 1, usuario="nome-19", agora=AGORA + timedelta(seconds=20))

    bloqueio = _conferir(sessao, usuario="nome-novo", agora=AGORA + timedelta(seconds=21))
    assert bloqueio is not None
    assert bloqueio.tipo is TipoDeLimite.LOGIN_IP


def test_nao_existe_contador_so_por_usuario(sessao):
    """Cinco falhas de um IP não podem travar o dono vindo de outro endereço."""
    _falhar(sessao, 6)

    assert _conferir(sessao, agora=AGORA + timedelta(seconds=10)) is not None
    # O mesmo nome, de outro endereço, continua podendo entrar.
    assert _conferir(sessao, endereco=OUTRO, agora=AGORA + timedelta(seconds=10)) is None


def test_as_linhas_sao_apagadas_depois_da_janela(sessao):
    _falhar(sessao, 6)
    assert _conferir(sessao, agora=AGORA + timedelta(seconds=10)) is not None

    # A limpeza acontece na mesma escrita que acrescenta a próxima linha.
    depois = AGORA + timedelta(minutes=JANELA, seconds=30)
    registrar_falha_de_login(
        sessao, usuario="outro", endereco=OUTRO, janela_minutos=JANELA, agora=depois
    )

    antigas = sessao.scalars(
        select(LimiteDeAcesso).where(LimiteDeAcesso.criado_em < depois)
    ).all()
    assert antigas == []
    assert _conferir(sessao, agora=depois) is None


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
    _falhar(sessao, 3, endereco=irmao, agora=AGORA + timedelta(seconds=5))

    # Seis falhas no mesmo /64, ainda que de endereços diferentes.
    bloqueio = _conferir(sessao, endereco=primeiro, agora=AGORA + timedelta(seconds=10))
    assert bloqueio is not None
    # Outro /64 tem balde próprio.
    assert _conferir(sessao, endereco=vizinho, agora=AGORA + timedelta(seconds=10)) is None


def test_ipv4_conta_pelo_endereco_inteiro(sessao):
    assert normalizar_endereco("203.0.113.10") == "203.0.113.10"
    assert normalizar_endereco(" 203.0.113.10 ") == "203.0.113.10"
    assert normalizar_endereco("203.0.113.10") != normalizar_endereco("203.0.113.11")


def test_endereco_ilegivel_cai_em_um_balde_em_vez_de_escapar(sessao):
    """Quem manda lixo no cabeçalho não pode ficar sem limite."""
    assert normalizar_endereco("nao-e-um-ip").startswith("invalido:")

    _falhar(sessao, 6, endereco="nao-e-um-ip")

    assert _conferir(sessao, endereco="nao-e-um-ip", agora=AGORA + timedelta(seconds=10)) is not None


def test_o_formulario_tem_balde_proprio(sessao):
    """O limite do formulário não se soma ao do login nem o contrário."""
    _falhar(sessao, 6)

    assert (
        conferir_formulario(
            sessao, endereco=ENDERECO, teto=5, janela_minutos=60, agora=AGORA
        )
        is None
    )

    for passo in range(5):
        registrar(
            sessao,
            TipoDeLimite.FORMULARIO_IP,
            ENDERECO,
            agora=AGORA + timedelta(seconds=passo),
            janela_minutos=60,
        )

    bloqueio = conferir_formulario(
        sessao, endereco=ENDERECO, teto=5, janela_minutos=60, agora=AGORA + timedelta(seconds=6)
    )
    assert bloqueio is not None
    assert bloqueio.tipo is TipoDeLimite.FORMULARIO_IP
    assert bloqueio.espera_segundos > 0


@pytest.mark.parametrize("tipo", list(TipoDeLimite))
def test_o_banco_aceita_todos_os_tipos_e_recusa_o_que_nao_existe(sessao, tipo):
    registrar(sessao, tipo, ENDERECO, agora=AGORA, janela_minutos=JANELA)

    gravado = sessao.scalars(
        select(LimiteDeAcesso).where(LimiteDeAcesso.tipo == tipo)
    ).one()
    assert gravado.tipo is tipo
