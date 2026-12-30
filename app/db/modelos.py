"""Modelos persistidos pela API, pelo worker e pelo processo do Telegram."""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.formatos import (
    CONTEUDO_DE_ARTIGO_MAXIMO,
    NOME_DE_USUARIO_MAXIMO,
    TEXTO_MAXIMO,
    TITULO_DE_ARTIGO_MAXIMO,
    AutorMensagem,
    CanalTicket,
    Categoria,
    EstadoDeEnvio,
    OrigemClassificacao,
    Prioridade,
    StatusTicket,
    TipoDeLimite,
)

# Configuração de busca textual do PostgreSQL usada pelos artigos. Em
# `portuguese`, o banco já conhece as palavras vazias e os radicais do idioma.
CONFIGURACAO_DE_BUSCA = "portuguese"

# O título pesa mais que o conteúdo na ordenação: uma regra chamada “Reembolso
# da assinatura” responde melhor a quem pede reembolso do que outra que apenas
# cita a palavra no meio do texto. `A` e `B` são os pesos padrão do `ts_rank`.
VETOR_DE_BUSCA = (
    f"setweight(to_tsvector('{CONFIGURACAO_DE_BUSCA}', titulo), 'A')"
    f" || setweight(to_tsvector('{CONFIGURACAO_DE_BUSCA}', conteudo), 'B')"
)


def _texto_curto(coluna: str, limite: int) -> str:
    """Condição que recusa texto em branco e texto maior que o limite da API.

    O banco repete o limite porque o processo do Telegram também grava mensagem,
    sem passar pelos esquemas da API.
    """
    return f"char_length(btrim({coluna})) BETWEEN 1 AND {limite}"


class Base(DeclarativeBase):
    pass


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        sa.CheckConstraint("tentativas >= 0", name="ck_tickets_tentativas"),
        sa.CheckConstraint(
            "resolvido_em IS NULL OR status = 'classificado'",
            name="ck_tickets_resolvido_classificado",
        ),
        # O formulário pede o e-mail e não tem chat; o Telegram pede o chat e o
        # e-mail é opcional, porque o cliente do bot não informa endereço.
        sa.CheckConstraint(
            "canal <> 'formulario'"
            " OR (email IS NOT NULL AND telegram_chat_id IS NULL)",
            name="ck_tickets_canal_formulario",
        ),
        sa.CheckConstraint(
            "canal <> 'telegram' OR telegram_chat_id IS NOT NULL",
            name="ck_tickets_canal_telegram",
        ),
        sa.Index(
            "ix_tickets_pendentes",
            "proxima_tentativa_em",
            "id",
            postgresql_where=sa.text("status = 'pendente'"),
        ),
        # Um chat tem no máximo um ticket aberto: sem isto, duas mensagens quase
        # simultâneas abririam dois tickets para a mesma conversa, e a resposta
        # do atendente sairia pelo ticket errado. Aberto continua sendo
        # `resolvido_em` nulo, o mesmo recorte do painel.
        sa.Index(
            "ux_tickets_chat_aberto",
            "telegram_chat_id",
            unique=True,
            postgresql_where=sa.text(
                "telegram_chat_id IS NOT NULL AND resolvido_em IS NULL"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    nome: Mapped[str] = mapped_column(sa.Text)
    email: Mapped[str | None] = mapped_column(sa.Text)
    # O texto que a IA classifica. A conversa fica em `mensagens`, e o worker
    # continua lendo só este campo.
    mensagem: Mapped[str] = mapped_column(sa.Text)
    canal: Mapped[CanalTicket] = mapped_column(
        sa.Enum(
            CanalTicket,
            name="ck_tickets_canal",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        ),
        server_default=CanalTicket.FORMULARIO.value,
    )
    telegram_chat_id: Mapped[int | None] = mapped_column(sa.BigInteger)
    status: Mapped[StatusTicket] = mapped_column(
        sa.Enum(
            StatusTicket,
            name="ck_tickets_status",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        ),
        server_default=StatusTicket.PENDENTE.value,
    )
    tentativas: Mapped[int] = mapped_column(server_default=sa.text("0"))
    proxima_tentativa_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    resolvido_em: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class Classificacao(Base):
    __tablename__ = "classificacoes"
    __table_args__ = (sa.Index("ix_classificacoes_ticket_id", "ticket_id"),)

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    ticket_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey("tickets.id"))
    origem: Mapped[OrigemClassificacao] = mapped_column(
        sa.Enum(
            OrigemClassificacao,
            name="ck_classificacoes_origem",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        )
    )
    categoria: Mapped[Categoria] = mapped_column(
        sa.Enum(
            Categoria,
            name="ck_classificacoes_categoria",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        )
    )
    prioridade: Mapped[Prioridade] = mapped_column(
        sa.Enum(
            Prioridade,
            name="ck_classificacoes_prioridade",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        )
    )
    assunto: Mapped[str] = mapped_column(sa.Text)
    resposta_sugerida: Mapped[str | None] = mapped_column(sa.Text)
    modelo: Mapped[str | None] = mapped_column(sa.Text)
    versao_prompt: Mapped[str | None] = mapped_column(sa.Text)
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )


class TentativaIA(Base):
    __tablename__ = "tentativas_ia"
    __table_args__ = (sa.Index("ix_tentativas_ia_ticket_id", "ticket_id"),)

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    ticket_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey("tickets.id"))
    resultado: Mapped[str] = mapped_column(sa.Text)
    erro: Mapped[str | None] = mapped_column(sa.Text)
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )


class Mensagem(Base):
    """Uma fala da conversa do ticket, em qualquer direção.

    As mensagens que chegam de fora trazem o par de ids do Telegram e nada de
    envio. As que saem nascem com `envio_estado` em `pendente`: a API só grava, e
    quem entrega é o processo do Telegram. O id da mensagem no Telegram chega
    depois, quando a entrega é confirmada.
    """

    __tablename__ = "mensagens"
    __table_args__ = (
        sa.CheckConstraint(_texto_curto("texto", TEXTO_MAXIMO), name="ck_mensagens_texto"),
        sa.CheckConstraint("envio_tentativas >= 0", name="ck_mensagens_envio_tentativas"),
        # Mensagem do cliente chegou de fora, então não há o que entregar.
        sa.CheckConstraint(
            "autor <> 'cliente' OR envio_estado IS NULL",
            name="ck_mensagens_envio_do_cliente",
        ),
        # A chave identifica um envio, então ela existe exatamente nas mensagens
        # que têm envio.
        sa.CheckConstraint(
            "(envio_estado IS NULL) = (chave_envio IS NULL)",
            name="ck_mensagens_envio_com_chave",
        ),
        # O id de uma mensagem no Telegram só faz sentido junto do chat dela.
        sa.CheckConstraint(
            "telegram_message_id IS NULL OR telegram_chat_id IS NOT NULL",
            name="ck_mensagens_telegram_par",
        ),
        sa.Index("ix_mensagens_ticket_id", "ticket_id", "id"),
        # Barra a duplicata na entrada: o Telegram reentrega o mesmo update
        # quando a confirmação se perde, e o par de ids é o que não muda entre
        # uma entrega e outra, ao contrário do `update_id`.
        sa.Index(
            "ux_mensagens_telegram",
            "telegram_chat_id",
            "telegram_message_id",
            unique=True,
            postgresql_where=sa.text("telegram_message_id IS NOT NULL"),
        ),
        # Barra a duplicata na saída: repetir a chave devolve a mensagem que já
        # está gravada, em vez de enviar a mesma resposta duas vezes.
        sa.Index(
            "ux_mensagens_chave_envio",
            "chave_envio",
            unique=True,
            postgresql_where=sa.text("chave_envio IS NOT NULL"),
        ),
        # Fila de envio, no mesmo formato do índice dos tickets pendentes.
        sa.Index(
            "ix_mensagens_envio_pendente",
            "envio_proxima_tentativa_em",
            "id",
            postgresql_where=sa.text("envio_estado = 'pendente'"),
        ),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    ticket_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey("tickets.id"))
    autor: Mapped[AutorMensagem] = mapped_column(
        sa.Enum(
            AutorMensagem,
            name="ck_mensagens_autor",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        )
    )
    texto: Mapped[str] = mapped_column(sa.Text)
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    telegram_chat_id: Mapped[int | None] = mapped_column(sa.BigInteger)
    telegram_message_id: Mapped[int | None] = mapped_column(sa.BigInteger)
    chave_envio: Mapped[UUID | None] = mapped_column(sa.Uuid)
    envio_estado: Mapped[EstadoDeEnvio | None] = mapped_column(
        sa.Enum(
            EstadoDeEnvio,
            name="ck_mensagens_envio_estado",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        )
    )
    envio_tentativas: Mapped[int] = mapped_column(server_default=sa.text("0"))
    envio_proxima_tentativa_em: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True)
    )
    envio_erro: Mapped[str | None] = mapped_column(sa.Text)


class Artigo(Base):
    """Uma regra da empresa que a IA pode consultar para sugerir a resposta.

    Não existe exclusão: um artigo sai de circulação com `ativo` em falso.
    Apagar quebraria as classificações que o usaram, e quem tira uma regra do ar
    hoje pode querer a redação dela de volta amanhã.

    `chave` identifica as regras iniciais do arquivo versionado, para a carga
    poder rodar de novo sem duplicar. Artigo criado pelo painel não tem chave.

    `categoria` é opcional porque uma regra pode valer para mais de uma: o prazo
    de reembolso aparece tanto em financeiro quanto em cancelamento.
    """

    __tablename__ = "artigos"
    __table_args__ = (
        sa.CheckConstraint(
            _texto_curto("titulo", TITULO_DE_ARTIGO_MAXIMO), name="ck_artigos_titulo"
        ),
        sa.CheckConstraint(
            _texto_curto("conteudo", CONTEUDO_DE_ARTIGO_MAXIMO),
            name="ck_artigos_conteudo",
        ),
        sa.Index(
            "ux_artigos_chave",
            "chave",
            unique=True,
            postgresql_where=sa.text("chave IS NOT NULL"),
        ),
        # A busca só olha os artigos ativos, então o índice guarda só eles.
        sa.Index(
            "ix_artigos_busca",
            "busca",
            postgresql_using="gin",
            postgresql_where=sa.text("ativo"),
        ),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    chave: Mapped[str | None] = mapped_column(sa.Text)
    titulo: Mapped[str] = mapped_column(sa.Text)
    conteudo: Mapped[str] = mapped_column(sa.Text)
    categoria: Mapped[Categoria | None] = mapped_column(
        sa.Enum(
            Categoria,
            name="ck_artigos_categoria",
            native_enum=False,
            create_constraint=True,
            values_callable=list,
        )
    )
    ativo: Mapped[bool] = mapped_column(server_default=sa.true())
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    # O banco mantém o vetor junto da linha: a busca nunca precisa recalcular o
    # texto de cada artigo, e uma edição pelo painel já atualiza o índice.
    busca: Mapped[str] = mapped_column(
        TSVECTOR, sa.Computed(VETOR_DE_BUSCA, persisted=True)
    )


class ArtigoDaClassificacao(Base):
    """Uma regra que a IA usou para montar aquela classificação.

    O título e o conteúdo são uma cópia do artigo no momento da classificação. A
    resposta sugerida nasceu daquela redação, então mostrar o texto de hoje ao
    lado de uma sugestão de antes contaria uma história falsa de por que a IA
    respondeu aquilo. A cópia também sobrevive à desativação do artigo.

    `artigo_id` continua gravado para o painel ligar a sugestão à regra atual.
    """

    __tablename__ = "classificacao_artigos"
    __table_args__ = (
        sa.CheckConstraint(
            _texto_curto("titulo", TITULO_DE_ARTIGO_MAXIMO),
            name="ck_classificacao_artigos_titulo",
        ),
        sa.CheckConstraint(
            _texto_curto("conteudo", CONTEUDO_DE_ARTIGO_MAXIMO),
            name="ck_classificacao_artigos_conteudo",
        ),
        # Uma regra entra uma vez por classificação: a IA pode repetir o mesmo id
        # na resposta, e isso não é uma segunda regra.
        sa.Index(
            "ux_classificacao_artigos",
            "classificacao_id",
            "artigo_id",
            unique=True,
        ),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    classificacao_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey("classificacoes.id")
    )
    artigo_id: Mapped[int] = mapped_column(sa.BigInteger, sa.ForeignKey("artigos.id"))
    titulo: Mapped[str] = mapped_column(sa.Text)
    conteudo: Mapped[str] = mapped_column(sa.Text)


class Usuario(Base):
    """Quem entra no painel. Criado por comando, nunca por cadastro aberto.

    `senha_hash` guarda o `scrypt` **com os parâmetros juntos**, no formato
    `scrypt$n=...,r=...,p=...,dklen=...$<sal>$<derivado>`. Guardá-los na linha,
    e não no código, é o que deixa subir o custo depois sem invalidar as senhas
    de quem já existe: a verificação usa os parâmetros daquela linha, e a próxima
    troca de senha grava os novos.
    """

    __tablename__ = "usuarios"
    __table_args__ = (
        sa.CheckConstraint(
            _texto_curto("nome", NOME_DE_USUARIO_MAXIMO), name="ck_usuarios_nome"
        ),
        sa.Index("ux_usuarios_nome", "nome", unique=True),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    nome: Mapped[str] = mapped_column(sa.Text)
    senha_hash: Mapped[str] = mapped_column(sa.Text)
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    senha_trocada_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )


class Sessao(Base):
    """Uma entrada no painel, identificada por um token que só o cliente tem.

    A tabela guarda o **hash** do token, nunca o token. `sha256` basta: o token
    já tem 256 bits de aleatoriedade, então não há o que adivinhar por força
    bruta, e um hash caro custaria tempo em toda requisição do painel.

    `expira_em` é quem decide. O cookie leva `Max-Age` igual a este valor, mas
    cookie é dado do cliente, e dado do cliente não decide validade.
    """

    __tablename__ = "sessoes"
    __table_args__ = (
        sa.Index("ux_sessoes_token", "token_hash", unique=True),
        sa.Index("ix_sessoes_expira_em", "expira_em"),
        sa.Index("ix_sessoes_usuario_id", "usuario_id"),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        sa.BigInteger, sa.ForeignKey("usuarios.id", ondelete="CASCADE")
    )
    token_hash: Mapped[str] = mapped_column(sa.Text)
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
    expira_em: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))


class LimiteDeAcesso(Base):
    """Uma linha por evento contado: falha de login ou ticket do formulário.

    Fica no PostgreSQL, e não em memória do processo, porque a API pode subir em
    mais de um processo e um contador por processo multiplicaria o limite pelo
    número deles. O banco já é a fila do projeto; ser também o contador não
    acrescenta peça nenhuma.

    `endereco_hash` é `sha256` da forma normalizada do endereço. Isso tira o
    endereço em claro da tabela e dos backups, mas **não é segredo contra quem
    tem o banco**: o espaço do IPv4 é pequeno o bastante para ser varrido
    inteiro. O que limita a exposição é a linha viver minutos — elas são apagadas
    ao fim da janela, na mesma escrita que acrescenta a próxima.
    """

    __tablename__ = "limites_de_acesso"
    __table_args__ = (
        sa.Index("ix_limites_de_acesso_busca", "tipo", "endereco_hash", "criado_em"),
        sa.Index("ix_limites_de_acesso_criado_em", "criado_em"),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, sa.Identity(), primary_key=True)
    tipo: Mapped[TipoDeLimite] = mapped_column(
        sa.Enum(
            TipoDeLimite,
            name="ck_limites_de_acesso_tipo",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum: [valor.value for valor in enum],
        )
    )
    endereco_hash: Mapped[str] = mapped_column(sa.Text)
    # O nome, e não o id: a contagem do par usuário + IP precisa valer também
    # para um nome que não existe, senão a varredura de nomes escaparia dela.
    usuario: Mapped[str | None] = mapped_column(sa.Text)
    criado_em: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now()
    )
