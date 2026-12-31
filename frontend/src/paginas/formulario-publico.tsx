/** Formulário público de atendimento.
 *
 * Duas metades: a azul apresenta o serviço, a branca recebe a mensagem. No
 * celular a parte azul vira um cabeçalho, porque lado a lado não sobraria
 * largura para os campos.
 *
 * O envio só depende da API, que grava o ticket como pendente e confirma com o
 * número. A classificação fica a cargo do worker, então a confirmação aparece
 * mesmo com a IA indisponível.
 */

import {
  useEffect,
  useId,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
  type ReactNode,
} from "react"
import { CircleCheck } from "lucide-react"
import { Link } from "react-router"

import { ErroDaApi } from "@/api/cliente"
import { MENSAGEM_MAXIMA } from "@/api/limites"
import {
  CAMPOS,
  criarTicket,
  separarErrosDaApi,
  validarEnvio,
  type CampoDoEnvio,
  type EnvioDeTicket,
  type ErrosPorCampo,
  type TicketCriado,
} from "@/api/tickets"
import { Marca, SimboloDaMarca } from "@/componentes/marca"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { contarCaracteres, textoEnviado } from "@/lib/texto"
import { MOTIVO_DO_BOTAO, useDemonstracao } from "@/componentes/demonstracao"

const VAZIO: EnvioDeTicket = { nome: "", email: "", mensagem: "" }

const CAMPO =
  "w-full rounded-[9px] border border-input bg-card px-3 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
const BOTAO =
  "inline-flex h-11 w-full items-center justify-center gap-2 rounded-[9px] border border-border bg-card px-3.5 font-[550] outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
const BOTAO_PRINCIPAL =
  "inline-flex h-11 w-full items-center justify-center gap-2 rounded-[9px] border border-primary bg-primary px-3.5 font-[550] text-primary-foreground outline-none hover:bg-primary-strong focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"

const FALHA_NO_ENVIO =
  "Não foi possível enviar a sua mensagem agora. O texto continua aqui; tente novamente."

function semOErroDe(erros: ErrosPorCampo, campo: CampoDoEnvio): ErrosPorCampo {
  const restantes = { ...erros }
  delete restantes[campo]
  return restantes
}

function Campo({
  id,
  rotulo,
  erro,
  dica,
  children,
}: {
  id: string
  rotulo: string
  erro?: string
  dica?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="mb-4 grid gap-1.5">
      <Label htmlFor={id} className="text-[13px] font-[550]">
        {rotulo}
      </Label>
      {children}
      {/* O erro vem logo abaixo do campo; a dica fica depois dele. */}
      {erro ? (
        <p
          id={`${id}-erro`}
          role="alert"
          className="text-[13px] text-destructive"
        >
          {erro}
        </p>
      ) : null}
      {dica}
    </div>
  )
}

/** A metade azul: marca, frase e o símbolo ampliado ao fundo. */
function Apresentacao() {
  return (
    <div className="relative flex flex-col overflow-hidden bg-primary px-5 pt-6 pb-7 text-primary-foreground menu:px-12 menu:py-10">
      <Link
        to="/"
        className="relative w-fit rounded-[9px] outline-none focus-visible:ring-3 focus-visible:ring-primary-foreground/50"
      >
        <Marca invertido />
      </Link>
      <h1 className="relative mt-7 max-w-[12em] text-[clamp(28px,3.1vw,42px)] leading-[1.12] font-[650] tracking-[-0.03em] text-balance menu:mt-auto">
        Conte o que aconteceu. A gente encaminha.
      </h1>
      <p className="relative mt-3.5 max-w-[34em] text-[15px] leading-relaxed text-primary-foreground/90 menu:mb-auto menu:text-base">
        Sua mensagem chega à pessoa certa e a resposta vai para o seu{" "}
        <span className="whitespace-nowrap">e-mail</span>.
      </p>
      {/* Decoração: o mesmo símbolo da marca, ampliado e apagado ao fundo. */}
      <SimboloDaMarca
        espessura={1.1}
        className="pointer-events-none absolute -right-14 -bottom-10 w-[260px] opacity-[0.16] menu:w-[460px]"
      />
    </div>
  )
}

function Confirmacao({
  ticket,
  aoRecomecar,
}: {
  ticket: TicketCriado
  aoRecomecar: () => void
}) {
  const titulo = useRef<HTMLHeadingElement>(null)

  // Depois do envio, o foco vai para a confirmação: sem isso, quem usa teclado
  // ou leitor de tela continuaria no botão de um formulário que saiu da tela.
  useEffect(() => {
    titulo.current?.focus()
  }, [])

  return (
    <section
      aria-labelledby="confirmacao-titulo"
      className="w-full max-w-[440px]"
    >
      <p className="mb-3.5 inline-flex h-6 items-center gap-1.5 rounded-[7px] bg-success-soft pr-2.5 pl-[7px] text-xs font-[550] text-success">
        <CircleCheck aria-hidden="true" className="size-[13px]" />
        Mensagem recebida
      </p>
      <h2
        id="confirmacao-titulo"
        ref={titulo}
        tabIndex={-1}
        className="text-[22px] font-[650] tracking-[-0.02em] outline-none"
      >
        Seu ticket é o {ticket.id}
      </h2>
      <p className="mt-3 mb-5 leading-relaxed text-muted-foreground">
        Vamos responder pelo e-mail informado.
      </p>
      <div className="grid gap-2.5">
        <button type="button" onClick={aoRecomecar} className={BOTAO}>
          Enviar outra mensagem
        </button>
        <Link to="/painel" className={BOTAO}>
          Ver o painel
        </Link>
      </div>
    </section>
  )
}

export function FormularioPublico() {
  const demonstracao = useDemonstracao()
  const identificador = useId()
  const [valores, setValores] = useState<EnvioDeTicket>(VAZIO)
  const [erros, setErros] = useState<ErrosPorCampo>({})
  const [falha, setFalha] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const [criado, setCriado] = useState<TicketCriado | null>(null)

  const idDoCampo = (campo: CampoDoEnvio) => `${identificador}-${campo}`
  const idDoContador = `${identificador}-contador`

  function atribuir(campo: CampoDoEnvio, valor: string) {
    setValores((anteriores) => ({ ...anteriores, [campo]: valor }))
    // O aviso sai assim que o campo muda; a conferência inteira volta no envio.
    setErros((anteriores) => semOErroDe(anteriores, campo))
  }

  function recomecar() {
    setValores(VAZIO)
    setErros({})
    setFalha(null)
    setCriado(null)
  }

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setFalha(null)

    const encontrados = validarEnvio(valores)
    setErros(encontrados)

    const primeiro = CAMPOS.find((campo) => encontrados[campo])
    if (primeiro) {
      document.getElementById(idDoCampo(primeiro))?.focus()
      return
    }

    setEnviando(true)
    try {
      setCriado(await criarTicket(valores))
    } catch (erro) {
      if (erro instanceof ErroDaApi && erro.status === 422) {
        const { campos, gerais } = separarErrosDaApi(erro.erros)
        setErros(campos)
        setFalha(
          gerais[0] ?? (Object.keys(campos).length > 0 ? null : erro.message)
        )
        return
      }
      // O texto digitado continua no estado, então nada se perde na falha.
      setFalha(FALHA_NO_ENVIO)
    } finally {
      setEnviando(false)
    }
  }

  function atributos(campo: CampoDoEnvio) {
    const descricoes = [
      erros[campo] ? `${idDoCampo(campo)}-erro` : null,
      campo === "mensagem" ? idDoContador : null,
    ].filter(Boolean)

    return {
      id: idDoCampo(campo),
      name: campo,
      value: valores[campo],
      disabled: enviando,
      "aria-invalid": Boolean(erros[campo]),
      "aria-describedby": descricoes.length ? descricoes.join(" ") : undefined,
      onChange: (evento: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
        atribuir(campo, evento.target.value),
    }
  }

  // A contagem segue o que será enviado: pontos de código, sem o espaço das
  // extremidades, igual ao limite que a API aplica.
  const escritos = contarCaracteres(textoEnviado(valores.mensagem))

  const metades =
    "grid altura-minima-da-tela bg-card menu:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]"
  const branca = "grid place-items-center px-5 py-7 menu:px-6 menu:py-10"

  if (criado) {
    return (
      <div className={metades}>
        <Apresentacao />
        <div className={branca}>
          <Confirmacao ticket={criado} aoRecomecar={recomecar} />
        </div>
      </div>
    )
  }

  return (
    <div className={metades}>
      <Apresentacao />
      <div className={branca}>
        <form className="w-full max-w-[440px]" onSubmit={enviar} noValidate>
          <h2 className="mb-5 text-[22px] font-[650] tracking-[-0.02em]">
            Fale com o atendimento
          </h2>

          <Campo id={idDoCampo("nome")} rotulo="Nome" erro={erros.nome}>
            <Input
              {...atributos("nome")}
              autoComplete="name"
              className={`h-11 ${CAMPO}`}
            />
          </Campo>

          <Campo id={idDoCampo("email")} rotulo="E-mail" erro={erros.email}>
            <Input
              {...atributos("email")}
              type="email"
              autoComplete="email"
              className={`h-11 ${CAMPO}`}
            />
          </Campo>

          <Campo
            id={idDoCampo("mensagem")}
            rotulo="Mensagem"
            erro={erros.mensagem}
            dica={
              <p
                id={idDoContador}
                className={
                  escritos > MENSAGEM_MAXIMA
                    ? "text-xs text-destructive"
                    : "text-xs text-muted-foreground"
                }
              >
                {escritos} de {MENSAGEM_MAXIMA} caracteres
              </p>
            }
          >
            {/* `field-sizing-content` do preset ignora `rows`, então a altura
                inicial vem da classe. */}
            <Textarea
              {...atributos("mensagem")}
              rows={6}
              className={`min-h-32 resize-y py-[11px] leading-relaxed ${CAMPO}`}
            />
          </Campo>

          {falha ? (
            <p role="alert" className="mb-3 text-[13px] text-destructive">
              {falha}
            </p>
          ) : null}

          <button
            type="submit"
            disabled={enviando || demonstracao}
            title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
            className={BOTAO_PRINCIPAL}
          >
            {enviando
              ? "Enviando..."
              : falha
                ? "Tentar novamente"
                : "Enviar mensagem"}
          </button>
        </form>
      </div>
    </div>
  )
}
