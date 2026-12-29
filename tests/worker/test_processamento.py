from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import event, func, select
from sqlalchemy.orm import sessionmaker

from app.config import Configuracao, ler_configuracao
from app.db.modelos import Classificacao, TentativaIA, Ticket
from app.formatos import OrigemClassificacao, StatusTicket
from app.ia.contrato import APIIndisponivel, RespostaInvalida, TempoLimiteIA
from app.ia.falso import RESPOSTA_PADRAO, ClienteIAFalso
from app.worker import ciclo, processamento
from app.worker.fila import reservar_ticket


def agora_do_banco(sessoes):
    """Relógio do PostgreSQL, a mesma origem de `proxima_tentativa_em`.

    O reagendamento é gravado com `clock_timestamp()` do banco. Comparar esse
    valor com o relógio do processo de teste falharia por uma diferença de
    frações de milissegundo entre as duas máquinas, que é o caso quando o banco
    roda em contêiner.
    """
    with sessoes() as sessao:
        return sessao.scalar(select(func.clock_timestamp()))


def consultar_resultado(sessoes, ticket_id):
    with sessoes() as sessao:
        ticket = sessao.get(Ticket, ticket_id)
        classificacoes = sessao.scalars(
            select(Classificacao).where(Classificacao.ticket_id == ticket_id)
        ).all()
        chamadas = sessao.execute(
            select(TentativaIA.resultado, TentativaIA.erro)
            .where(TentativaIA.ticket_id == ticket_id)
            .order_by(TentativaIA.id)
        ).all()
        return ticket, classificacoes, chamadas


@pytest.fixture
def relogio_worker(monkeypatch):
    class Relogio:
        agora = 100.0

        def monotonic(self):
            return self.agora

        def sleep(self, segundos):
            self.agora += segundos

    relogio = Relogio()
    monkeypatch.setattr(ciclo, "monotonic", relogio.monotonic)
    monkeypatch.setattr(processamento, "monotonic", relogio.monotonic)
    monkeypatch.setattr(processamento, "sleep", relogio.sleep)
    return relogio


@pytest.mark.parametrize("repetir", [False, True])
def test_classificacao_valida_e_registro_de_cada_chamada(
    sessoes, criar_ticket, repetir
):
    ticket_id = criar_ticket()
    reserva = reservar_ticket(sessoes)
    respostas = [RespostaInvalida()] if repetir else []

    processamento.processar_ticket(
        sessoes, ClienteIAFalso(respostas), Configuracao(), reserva
    )

    ticket, classificacoes, chamadas = consultar_resultado(sessoes, ticket_id)
    assert ticket.status == StatusTicket.CLASSIFICADO
    assert ticket.tentativas == 1
    (classificacao,) = classificacoes
    assert classificacao.origem == OrigemClassificacao.IA
    for campo, valor in RESPOSTA_PADRAO.model_dump(exclude={"artigos_usados"}).items():
        assert getattr(classificacao, campo) == valor
    esperadas = [("resposta_invalida", "RespostaInvalida")] if repetir else []
    assert chamadas == [*esperadas, ("sucesso", None)]


def test_duas_respostas_invalidas_vai_para_revisao(sessoes, criar_ticket):
    ticket_id = criar_ticket()
    reserva = reservar_ticket(sessoes)
    cliente = ClienteIAFalso([RespostaInvalida(), RespostaInvalida()])

    processamento.processar_ticket(sessoes, cliente, Configuracao(), reserva)

    ticket, classificacoes, chamadas = consultar_resultado(sessoes, ticket_id)
    assert ticket.status == StatusTicket.REVISAO_MANUAL
    assert ticket.tentativas == 1
    assert classificacoes == []
    assert chamadas == [("resposta_invalida", "RespostaInvalida")] * 2


@pytest.mark.parametrize(
    ("falha", "resultado"),
    [(TempoLimiteIA, "timeout"), (APIIndisponivel, "api_indisponivel")],
)
@pytest.mark.parametrize("repetir", [False, True])
def test_falha_da_api_reagenda_ate_a_terceira_reserva(
    sessoes, criar_ticket, falha, resultado, repetir
):
    ticket_id = criar_ticket()
    # Os dois intervalos são diferentes de propósito: é o que mostra que a
    # primeira nova tentativa vem antes da segunda.
    configuracao = Configuracao(
        worker_primeiro_reagendamento_segundos=5, worker_reagendamento_segundos=17
    )
    agora = datetime.now(UTC)
    esperadas = []

    for numero in (1, 2, 3):
        reserva = reservar_ticket(sessoes, agora=agora)
        respostas = [falha()]
        if repetir:
            respostas.insert(0, RespostaInvalida())
            esperadas.append(("resposta_invalida", "RespostaInvalida"))
        esperadas.append((resultado, falha.__name__))
        antes = agora_do_banco(sessoes)
        processamento.processar_ticket(
            sessoes, ClienteIAFalso(respostas), configuracao, reserva
        )
        depois = agora_do_banco(sessoes)

        ticket, classificacoes, chamadas = consultar_resultado(sessoes, ticket_id)
        assert ticket.tentativas == numero
        assert classificacoes == []
        assert chamadas == esperadas
        if numero < 3:
            # A primeira falha espera pouco, porque uma conversa no Telegram
            # fica parada enquanto o ticket não é classificado.
            intervalo = timedelta(seconds=5 if numero == 1 else 17)
            assert ticket.status == StatusTicket.PENDENTE
            assert (
                antes + intervalo <= ticket.proxima_tentativa_em <= depois + intervalo
            )
            agora = ticket.proxima_tentativa_em
            assert (
                reservar_ticket(sessoes, agora=agora - timedelta(microseconds=1))
                is None
            )
        else:
            assert ticket.status == StatusTicket.REVISAO_MANUAL
            assert reservar_ticket(sessoes, agora=reserva.expira_em) is None


@pytest.mark.parametrize("tempo_registro", [0, 4, 7])
def test_prazo_por_chamada_e_prazo_total(
    sessoes, criar_ticket, monkeypatch, tempo_registro
):
    ticket_id = criar_ticket()
    reserva = reservar_ticket(sessoes)
    tempos = []
    relogio = 100
    monkeypatch.setattr(processamento, "monotonic", lambda: relogio)

    class ClienteComRelogio(ClienteIAFalso):
        def classificar(self, mensagem, *, timeout_segundos, artigos=()):
            nonlocal relogio
            tempos.append(timeout_segundos)
            if len(tempos) == 1:
                relogio += 4
            return super().classificar(
                mensagem, timeout_segundos=timeout_segundos, artigos=artigos
            )

    @event.listens_for(sessoes, "after_commit", once=True)
    def contabilizar_tempo_do_registro(_sessao):
        nonlocal relogio
        relogio += tempo_registro

    cliente = ClienteComRelogio([RespostaInvalida()])
    configuracao = Configuracao(ia_timeout_total_segundos=10)

    processamento.processar_ticket(sessoes, cliente, configuracao, reserva)

    ticket, _, chamadas = consultar_resultado(sessoes, ticket_id)
    assert chamadas[0] == ("resposta_invalida", "RespostaInvalida")
    if tempo_registro == 7:
        assert tempos == [5]
        assert len(chamadas) == 1
        assert ticket.status == StatusTicket.PENDENTE
    else:
        assert tempos == [5, min(5, 6 - tempo_registro)]
        assert chamadas[1:] == [("sucesso", None)]
        assert ticket.status == StatusTicket.CLASSIFICADO


@pytest.mark.parametrize(
    ("intervalo", "esperadas"),
    [
        (0, [(100, 5), (103, 5)]),
        (None, [(100, 5), (104, 5)]),
        (8, [(100, 5), (108, 2)]),
        (10, [(100, 5)]),
        (12, [(100, 5)]),
    ],
)
def test_repeticao_respeita_intervalo_entre_inicios_e_prazo_total(
    sessoes, criar_ticket, relogio_worker, intervalo, esperadas
):
    ticket_id = criar_ticket()
    reserva = reservar_ticket(sessoes)
    inicios_e_timeouts = []

    class ClienteComRelogio(ClienteIAFalso):
        def classificar(self, mensagem, *, timeout_segundos, artigos=()):
            inicios_e_timeouts.append((relogio_worker.agora, timeout_segundos))
            if len(inicios_e_timeouts) == 1:
                relogio_worker.sleep(3)
            return super().classificar(
                mensagem, timeout_segundos=timeout_segundos, artigos=artigos
            )

    configuracao = Configuracao(
        ia_cliente="gemini",
        ia_intervalo_minimo_segundos=intervalo,
        ia_timeout_total_segundos=10,
    )
    processamento.processar_ticket(
        sessoes, ClienteComRelogio([RespostaInvalida()]), configuracao, reserva
    )

    assert inicios_e_timeouts == esperadas
    ticket, _, chamadas = consultar_resultado(sessoes, ticket_id)
    assert ticket.tentativas == 1
    assert chamadas[0] == ("resposta_invalida", "RespostaInvalida")
    if len(esperadas) == 1:
        assert relogio_worker.agora == 110
        assert chamadas[1:] == []
        assert ticket.status == StatusTicket.PENDENTE
    else:
        assert chamadas[1:] == [("sucesso", None)]
        assert ticket.status == StatusTicket.CLASSIFICADO


@pytest.mark.parametrize(
    ("provedor", "segundo_inicio"), [("falso", 100), ("gemini", 104)]
)
def test_ciclo_respeita_intervalo_entre_tickets(
    sessoes, criar_ticket, relogio_worker, provedor, segundo_inicio
):
    criar_ticket()
    segundo = criar_ticket()
    inicios = []

    class ClienteComRelogio(ClienteIAFalso):
        def classificar(self, mensagem, *, timeout_segundos, artigos=()):
            inicios.append(relogio_worker.agora)
            return super().classificar(
                mensagem, timeout_segundos=timeout_segundos, artigos=artigos
            )

    ciclo.executar_worker(
        sessoes,
        ClienteComRelogio(),
        Configuracao(ia_cliente=provedor),
        lambda: len(inicios) == 2,
    )

    assert inicios == [100, segundo_inicio]
    ticket, _, chamadas = consultar_resultado(sessoes, segundo)
    assert ticket.status == StatusTicket.CLASSIFICADO
    assert chamadas == [("sucesso", None)]


@pytest.mark.parametrize("resposta_invalida", [False, True])
def test_worker_encerra_durante_espera_sem_iniciar_outra_chamada(
    sessoes, criar_ticket, relogio_worker, monkeypatch, resposta_invalida
):
    primeiro, segundo = criar_ticket(), criar_ticket()
    parar = False

    def esperar_e_solicitar_encerramento(segundos):
        nonlocal parar
        relogio_worker.sleep(segundos)
        parar = True

    monkeypatch.setattr(processamento, "sleep", esperar_e_solicitar_encerramento)
    cliente = ClienteIAFalso([RespostaInvalida()] if resposta_invalida else [])
    ciclo.executar_worker(
        sessoes, cliente, Configuracao(ia_cliente="gemini"), lambda: parar
    )

    ticket, _, chamadas = consultar_resultado(sessoes, primeiro)
    if resposta_invalida:
        assert ticket.status == StatusTicket.PENDENTE
        assert chamadas == [("resposta_invalida", "RespostaInvalida")]
        assert ticket.proxima_tentativa_em > agora_do_banco(sessoes)
    else:
        assert ticket.status == StatusTicket.CLASSIFICADO
        assert chamadas == [("sucesso", None)]
    assert ticket.tentativas == 1
    ticket_na_fila, _, chamadas = consultar_resultado(sessoes, segundo)
    assert ticket_na_fila.tentativas == 0
    assert chamadas == []
    assert 100 < relogio_worker.agora < 104


@pytest.mark.parametrize("respostas", [(), (RespostaInvalida(),)])
def test_chamada_que_ultrapassa_o_limite_reagenda_sem_repetir(
    sessoes, criar_ticket, monkeypatch, respostas
):
    ticket_id = criar_ticket()
    reserva = reservar_ticket(sessoes)
    relogio = 100
    monkeypatch.setattr(processamento, "monotonic", lambda: relogio)

    class ClienteAtrasado(ClienteIAFalso):
        def classificar(self, mensagem, *, timeout_segundos, artigos=()):
            nonlocal relogio
            relogio += timeout_segundos + 1
            return super().classificar(
                mensagem, timeout_segundos=timeout_segundos, artigos=artigos
            )

    processamento.processar_ticket(
        sessoes, ClienteAtrasado(respostas), Configuracao(), reserva
    )

    ticket, classificacoes, chamadas = consultar_resultado(sessoes, ticket_id)
    assert ticket.status == StatusTicket.PENDENTE
    assert classificacoes == []
    assert chamadas == [("timeout", "TempoLimiteIA")]


def test_correcao_manual_pode_confirmar_enquanto_ia_classifica(
    sessoes, banco_worker, criar_ticket
):
    ticket_id = criar_ticket()
    reserva = reservar_ticket(sessoes)
    sessoes_manual = sessionmaker(banco_worker)

    class ClienteComCorrecaoManual(ClienteIAFalso):
        def classificar(self, mensagem, *, timeout_segundos, artigos=()):
            assert reservar_ticket(sessoes_manual) is None
            with sessoes_manual.begin() as sessao:
                ticket = sessao.get(Ticket, ticket_id, with_for_update=True)
                assert ticket.tentativas == 1
                ticket.status = StatusTicket.CLASSIFICADO
                sessao.add(
                    Classificacao(
                        ticket_id=ticket.id,
                        origem=OrigemClassificacao.MANUAL,
                        categoria=RESPOSTA_PADRAO.categoria,
                        prioridade=RESPOSTA_PADRAO.prioridade,
                        assunto="Assunto corrigido",
                    )
                )
            return super().classificar(
                mensagem, timeout_segundos=timeout_segundos, artigos=artigos
            )

    processamento.processar_ticket(
        sessoes, ClienteComCorrecaoManual(), Configuracao(), reserva
    )

    ticket, classificacoes, chamadas = consultar_resultado(sessoes, ticket_id)
    assert ticket.status == StatusTicket.CLASSIFICADO
    (classificacao,) = classificacoes
    assert classificacao.origem == OrigemClassificacao.MANUAL
    assert classificacao.assunto == "Assunto corrigido"
    assert chamadas == [("sucesso", None)]


@pytest.mark.parametrize("reservar_de_novo", [False, True])
def test_resposta_de_reserva_vencida_so_registra_a_chamada(
    sessoes, criar_ticket, reservar_de_novo
):
    ticket_id = criar_ticket()
    passado = datetime.now(UTC) - timedelta(minutes=5, seconds=1)
    reserva = reservar_ticket(sessoes, agora=passado)
    mais_recente = reservar_ticket(sessoes) if reservar_de_novo else reserva

    processamento.processar_ticket(sessoes, ClienteIAFalso(), Configuracao(), reserva)

    ticket, classificacoes, chamadas = consultar_resultado(sessoes, ticket_id)
    assert ticket.status == StatusTicket.PENDENTE
    assert ticket.tentativas == mais_recente.tentativa
    assert ticket.proxima_tentativa_em == mais_recente.expira_em
    assert classificacoes == []
    assert chamadas == [("sucesso", None)]


def test_terceira_reserva_vigente_pode_classificar(sessoes, criar_ticket):
    ticket_id = criar_ticket()
    agora = datetime.now(UTC)
    primeira = reservar_ticket(sessoes, agora=agora - timedelta(minutes=10))
    segunda = reservar_ticket(sessoes, agora=primeira.expira_em)
    terceira = reservar_ticket(sessoes, agora=segunda.expira_em)

    processamento.processar_ticket(sessoes, ClienteIAFalso(), Configuracao(), terceira)

    ticket, classificacoes, chamadas = consultar_resultado(sessoes, ticket_id)
    assert ticket.status == StatusTicket.CLASSIFICADO
    assert ticket.tentativas == 3
    assert len(classificacoes) == 1
    assert chamadas == [("sucesso", None)]


def test_ciclo_espera_apos_falha_e_processa_o_ticket_seguinte(
    sessoes, criar_ticket, relogio_worker, caplog
):
    primeiro, segundo = criar_ticket(), criar_ticket()
    chamadas = 0
    parar = False

    class ClienteComFalhaInesperada(ClienteIAFalso):
        def classificar(self, mensagem, *, timeout_segundos, artigos=()):
            nonlocal chamadas, parar
            chamadas += 1
            if chamadas == 1:
                raise RuntimeError("Falha inesperada")
            parar = True
            return super().classificar(
                mensagem, timeout_segundos=timeout_segundos, artigos=artigos
            )

    ciclo.executar_worker(
        sessoes,
        ClienteComFalhaInesperada(),
        Configuracao(worker_intervalo_consulta_segundos=3),
        lambda: parar,
    )

    ticket_com_falha, classificacoes, registros = consultar_resultado(sessoes, primeiro)
    assert ticket_com_falha.status == StatusTicket.PENDENTE
    assert classificacoes == []
    assert registros == [("erro_inesperado", "RuntimeError")]
    assert f"Falha ao processar o ticket {primeiro}" in caplog.text
    ticket_classificado, _, registros = consultar_resultado(sessoes, segundo)
    assert ticket_classificado.status == StatusTicket.CLASSIFICADO
    assert registros == [("sucesso", None)]
    assert relogio_worker.agora == 103


def test_intervalo_de_consulta_configuravel(monkeypatch):
    assert Configuracao().worker_intervalo_consulta_segundos == 2
    monkeypatch.setenv("WORKER_INTERVALO_CONSULTA_SEGUNDOS", "7")
    assert ler_configuracao().worker_intervalo_consulta_segundos == 7
    monkeypatch.setenv("WORKER_INTERVALO_CONSULTA_SEGUNDOS", "0")
    with pytest.raises(ValidationError, match="worker_intervalo_consulta_segundos"):
        ler_configuracao()


def test_regras_usadas_guardam_copia_e_descartam_id_inventado(
    sessoes, criar_ticket, caplog
):
    from app.db.modelos import Artigo, ArtigoDaClassificacao

    with sessoes.begin() as sessao:
        artigo = Artigo(
            chave="ajuda-teste",
            titulo="Ajuda com atendimento",
            conteudo="Preciso de ajuda para atendimento da assinatura.",
            ativo=True,
        )
        sessao.add(artigo)
        sessao.flush()
        artigo_id = artigo.id
    ticket_id = criar_ticket()
    reserva = reservar_ticket(sessoes)

    class ClienteComIdInventado(ClienteIAFalso):
        def classificar(self, mensagem, *, timeout_segundos, artigos=()):
            assert artigos[0].id == artigo_id
            return (
                super()
                .classificar(
                    mensagem, timeout_segundos=timeout_segundos, artigos=artigos
                )
                .model_copy(update={"artigos_usados": [artigo_id, 999999, artigo_id]})
            )

    processamento.processar_ticket(
        sessoes, ClienteComIdInventado(), Configuracao(), reserva
    )
    with sessoes.begin() as sessao:
        classificacao = sessao.scalar(
            select(Classificacao).where(Classificacao.ticket_id == ticket_id)
        )
        copias = sessao.scalars(
            select(ArtigoDaClassificacao).where(
                ArtigoDaClassificacao.classificacao_id == classificacao.id
            )
        ).all()
        assert len(copias) == 1
        assert copias[0].artigo_id == artigo_id
        assert copias[0].titulo == "Ajuda com atendimento"
        assert copias[0].conteudo == "Preciso de ajuda para atendimento da assinatura."
        copia_id = copias[0].id
        sessao.get(Artigo, artigo_id).conteudo = "Texto novo."
    with sessoes() as sessao:
        assert sessao.get(ArtigoDaClassificacao, copia_id).conteudo != "Texto novo."
    assert "regra não oferecida 999999 descartada" in caplog.text


def test_sem_regra_classifica_normalmente(sessoes, criar_ticket):
    from app.db.modelos import ArtigoDaClassificacao

    ticket_id = criar_ticket()
    reserva = reservar_ticket(sessoes)

    class ViuListaVazia(ClienteIAFalso):
        def classificar(self, mensagem, *, timeout_segundos, artigos=()):
            assert not artigos
            return super().classificar(
                mensagem, timeout_segundos=timeout_segundos, artigos=artigos
            )

    processamento.processar_ticket(sessoes, ViuListaVazia(), Configuracao(), reserva)
    with sessoes() as sessao:
        assert sessao.get(Ticket, ticket_id).status == StatusTicket.CLASSIFICADO
        assert sessao.scalars(select(ArtigoDaClassificacao)).all() == []
