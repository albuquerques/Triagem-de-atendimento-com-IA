/** Tela 1 do guia visual: formulário público de atendimento.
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
import { TopoPublico } from "@/componentes/topo"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { contarCaracteres, textoEnviado } from "@/lib/texto"

const VAZIO: EnvioDeTicket = { nome: "", email: "", mensagem: "" }

// Fundo cinza claro com o conteúdo em cartão branco, em uma coluna centralizada,
// como o guia visual pede para a tela pública.
const PAGINA = "min-h-dvh bg-muted"
const COLUNA = "mx-auto w-full max-w-[560px] px-4 py-10"
const CARTAO = "rounded-lg border border-border bg-card p-6 sm:p-8"

const FALHA_NO_ENVIO =
  "Não foi possível enviar a sua mensagem agora. O texto continua aqui; tente novamente."

// O preset marca o campo inválido com a borda e o anel vermelhos, que valem
// tanto com foco quanto sem ele: com mais de um campo inválido, o foco some no
// meio dos iguais. A variante composta tem especificidade maior e devolve o
// azul do foco por cima do estado inválido, como o guia pede para o foco.
const FOCO_EM_CAMPO_INVALIDO =
  "aria-invalid:focus-visible:border-ring aria-invalid:focus-visible:ring-ring/50"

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
    <div className="grid gap-2">
      <Label htmlFor={id}>{rotulo}</Label>
      {children}
      {/* O erro vem logo abaixo do campo; a dica fica depois dele. */}
      {erro ? (
        <p id={`${id}-erro`} role="alert" className="text-sm text-destructive">
          {erro}
        </p>
      ) : null}
      {dica}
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
    <section aria-labelledby="confirmacao-titulo" className="grid gap-4">
      <CircleCheck aria-hidden="true" className="size-6 text-primary" />
      <h1
        id="confirmacao-titulo"
        ref={titulo}
        tabIndex={-1}
        className="text-2xl font-semibold outline-none"
      >
        Mensagem recebida
      </h1>
      <p className="text-sm">
        O seu atendimento ficou registrado com o número{" "}
        <strong className="font-semibold">{ticket.id}</strong>.
      </p>
      <p className="text-sm text-muted-foreground">
        Nossa equipe vai analisar a mensagem e responder pelo e-mail informado.
      </p>
      <div>
        <Button type="button" size="lg" variant="outline" onClick={aoRecomecar}>
          Enviar outra mensagem
        </Button>
      </div>
    </section>
  )
}

export function FormularioPublico() {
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

  if (criado) {
    return (
      <div className={PAGINA}>
        <TopoPublico />
        <main className={COLUNA}>
          <div className={CARTAO}>
            <Confirmacao ticket={criado} aoRecomecar={recomecar} />
          </div>
        </main>
      </div>
    )
  }

  return (
    <div className={PAGINA}>
      <TopoPublico />
      <main className={COLUNA}>
        <div className={CARTAO}>
          <h1 className="text-2xl font-semibold">Falar com o atendimento</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Conte o que aconteceu. Respondemos pelo e-mail informado.
          </p>

          <form className="mt-8 grid gap-6" onSubmit={enviar} noValidate>
            <Campo id={idDoCampo("nome")} rotulo="Nome" erro={erros.nome}>
              <Input
                {...atributos("nome")}
                autoComplete="name"
                className={`h-10 ${FOCO_EM_CAMPO_INVALIDO}`}
              />
            </Campo>

            <Campo id={idDoCampo("email")} rotulo="E-mail" erro={erros.email}>
              <Input
                {...atributos("email")}
                type="email"
                autoComplete="email"
                className={`h-10 ${FOCO_EM_CAMPO_INVALIDO}`}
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
                rows={8}
                className={`min-h-40 ${FOCO_EM_CAMPO_INVALIDO}`}
              />
            </Campo>

            {falha ? (
              <p role="alert" className="text-sm text-destructive">
                {falha}
              </p>
            ) : null}

            <div>
              <Button type="submit" size="lg" disabled={enviando}>
                {enviando
                  ? "Enviando..."
                  : falha
                    ? "Tentar novamente"
                    : "Enviar mensagem"}
              </Button>
            </div>
          </form>
        </div>
      </main>
    </div>
  )
}
