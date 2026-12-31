/** Tela de entrada no painel.
 *
 * Um cartão branco sobre o fundo cinza, no visual do painel. Não há "criar
 * conta" nem "esqueci a senha", porque nenhuma das duas existe — o acesso se
 * cria por comando no servidor, como manda `docs/LOGIN.md`. Um link para uma
 * coisa que não existe seria pior do que a ausência dela, e explicar o comando
 * do servidor nesta tela seria contar como o sistema funciona a quem está
 * justamente do lado de fora dele.
 *
 * Os quatro desfechos de um envio aparecem de quatro jeitos, porque pedem
 * quatro coisas diferentes:
 *
 * - **enviando**: o botão vira "Entrando…" e os campos travam;
 * - **credencial**: aviso vermelho abaixo dos campos, com a senha limpa e o
 *   foco nela — e sem dizer se o usuário existe;
 * - **limite ou servidor ocupado**: um bloco cinza com relógio e a contagem
 *   regressiva, com o botão desligado até a hora de tentar;
 * - **rede**: aviso vermelho de conexão, e o botão vira "Tentar novamente".
 *
 * O que separa o 429 do erro de senha é justamente isto: cor, forma, texto e o
 * botão. Quem vê "Usuário ou senha incorretos" digita de novo e gasta o que
 * sobrou do limite; quem vê o relógio espera.
 */

import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react"
import { Clock, LogIn } from "lucide-react"
import { Link, useLocation, useNavigate } from "react-router"

import {
  ESPERA_PADRAO_SEGUNDOS,
  classificarFalhaDaEntrada,
  destinoSeguro,
  entrar,
  formatarEspera,
  type FalhaDaEntrada,
} from "@/api/sessao"
import { MOTIVO_DO_BOTAO, useDemonstracao } from "@/componentes/demonstracao"
import { Marca } from "@/componentes/marca"
import { useSessao } from "@/componentes/sessao"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

/** Nunca diz se o usuário existe: usuário inexistente e senha errada têm a
 * mesma resposta na API, e precisam ter a mesma na tela. Uma delas que falasse
 * em "usuário não encontrado" entregaria, de graça, quais nomes existem. */
export const AVISO_DE_CREDENCIAL = "Usuário ou senha incorretos."

export const AVISO_DE_REDE =
  "Não foi possível entrar agora. Verifique a conexão e tente novamente."

export const AVISO_DE_TENTATIVAS =
  "Muitas tentativas de entrada neste usuário ou a partir deste computador."

export const AVISO_DE_OCUPADO =
  "O servidor está conferindo outras senhas no momento."

const CAMPO =
  "h-11 w-full rounded-[9px] border border-input bg-card px-3 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"

const BOTAO_PRINCIPAL =
  "inline-flex h-11 w-full items-center justify-center gap-2 rounded-[9px] border border-primary bg-primary px-3.5 font-[550] text-primary-foreground outline-none hover:bg-primary-strong focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50"

type Campo = "usuario" | "senha"

const ROTULOS: Record<Campo, string> = { usuario: "Usuário", senha: "Senha" }

/** Conferência local só do que está vazio.
 *
 * Não é validação de senha — regra de senha é do servidor, e repeti-la aqui
 * criaria uma segunda definição. É para o campo em branco não virar tentativa:
 * cada falha conta no limite de 5 em 15 minutos, e gastar uma delas em um envio
 * que a pessoa nem completou seria trabalhar contra ela.
 */
function faltando(valores: Record<Campo, string>): Campo | null {
  if (!valores.usuario.trim()) return "usuario"
  if (!valores.senha) return "senha"
  return null
}

/** A espera do 429 e a do 503: quantos segundos ainda faltam.
 *
 * O que fica guardado é o **instante** em que ela acaba, e não um contador que
 * desce de um em um: assim a conta não depende de a aba ter ficado acordada —
 * uma aba que dormiu cinco minutos volta com o número certo, e não cinco
 * minutos atrasado.
 *
 * `comecar` já grava o primeiro valor junto com o instante, porque o bloco
 * precisa nascer com o número na tela. Esperar o primeiro giro do ciclo faria
 * ele aparecer zerado por um segundo — o que, em uma espera de 3 segundos, é a
 * terça parte dela.
 */
function useEspera(): {
  restante: number
  comecar: (segundos: number) => void
} {
  const [fim, setFim] = useState<number | null>(null)
  const [restante, setRestante] = useState(0)

  useEffect(() => {
    if (fim === null) return

    const ciclo = setInterval(() => {
      const falta = Math.max(0, Math.ceil((fim - Date.now()) / 1000))
      setRestante(falta)
      // Acabou: o ciclo se desliga, em vez de acordar a tela a cada segundo
      // pelo resto da visita.
      if (falta === 0) setFim(null)
    }, 1000)

    return () => clearInterval(ciclo)
  }, [fim])

  const comecar = useCallback((segundos: number) => {
    const inteiros = Math.max(0, Math.ceil(segundos))
    setRestante(inteiros)
    setFim(Date.now() + inteiros * 1000)
  }, [])

  return { restante, comecar }
}

function BlocoDeEspera({
  texto,
  restante,
}: {
  texto: string
  restante: number
}) {
  return (
    <div
      role="status"
      data-testid="aviso-de-espera"
      className="mb-4 flex items-start gap-2.5 rounded-[9px] border border-border bg-muted px-3 py-2.5 text-[13px] leading-relaxed"
    >
      <Clock aria-hidden="true" className="mt-px size-4 flex-none" />
      <span>
        {texto}{" "}
        {/* A contagem fica fora da região viva, com `aria-live="off"`: o bloco
            inteiro é anunciado uma vez, quando aparece, e o número que muda a
            cada segundo não faz o leitor de tela repetir a frase sessenta
            vezes por minuto. Ele continua legível a quem reler a tela. */}
        <strong aria-live="off" className="font-[550] tabular-nums">
          Tente de novo em {formatarEspera(restante)}.
        </strong>
      </span>
    </div>
  )
}

export function Entrada() {
  const identificador = useId()
  const navegar = useNavigate()
  const local = useLocation()
  const { entrou } = useSessao()

  const [valores, setValores] = useState<Record<Campo, string>>({
    usuario: "",
    senha: "",
  })
  const [vazio, setVazio] = useState<Campo | null>(null)
  const [enviando, setEnviando] = useState(false)
  const [falha, setFalha] = useState<FalhaDaEntrada | null>(null)

  const senha = useRef<HTMLInputElement>(null)
  // Quando a espera acaba o bloco some e o botão volta sozinho, porque os dois
  // dependem deste número: deixá-lo desligado obrigaria a recarregar a página.
  const { restante, comecar: esperar } = useEspera()
  const esperando = restante > 0
  // A demonstração não tem login, e `POST /api/sessao` é escrita como qualquer
  // outra: lá o servidor responde 403. Ninguém é mandado para cá — o painel
  // abre direto —, mas o endereço continua existindo, e quem o digitasse
  // receberia um erro sem relação nenhuma com a senha que escreveu.
  const demonstracao = useDemonstracao()

  const idDoCampo = (campo: Campo) => `${identificador}-${campo}`

  // O foco volta à senha depois do aviso, e não no `catch`: lá o campo ainda
  // está travado pelo envio, e campo travado não aceita foco.
  useEffect(() => {
    if (!enviando && falha?.tipo === "credencial") senha.current?.focus()
  }, [enviando, falha])

  function atribuir(campo: Campo, valor: string) {
    setValores((anteriores) => ({ ...anteriores, [campo]: valor }))
    if (vazio === campo) setVazio(null)
  }

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (enviando || esperando) return

    const branco = faltando(valores)
    setVazio(branco)
    if (branco) {
      document.getElementById(idDoCampo(branco))?.focus()
      return
    }

    setFalha(null)
    setEnviando(true)

    try {
      const sessao = await entrar({
        usuario: valores.usuario.trim(),
        senha: valores.senha,
      })
      entrou(sessao)
      navegar(destinoSeguro((local.state as { de?: unknown } | null)?.de), {
        replace: true,
      })
    } catch (erro) {
      const classificada = classificarFalhaDaEntrada(erro)
      setFalha(classificada)

      if (classificada.tipo === "credencial") {
        // A senha sai do campo: na quase totalidade das vezes é ela que está
        // errada, e deixá-la ali convida a reenviar a mesma coisa.
        setValores((anteriores) => ({ ...anteriores, senha: "" }))
      }

      if (
        classificada.tipo === "tentativas" ||
        classificada.tipo === "ocupado"
      ) {
        // Sem `Retry-After`, o limite usa a janela do contrato e o semáforo
        // usa poucos segundos, que é a ordem de grandeza da espera dele.
        esperar(
          classificada.segundos ??
            (classificada.tipo === "tentativas" ? ESPERA_PADRAO_SEGUNDOS : 5)
        )
      }
    } finally {
      setEnviando(false)
    }
  }

  function atributos(campo: Campo) {
    return {
      id: idDoCampo(campo),
      name: campo,
      value: valores[campo],
      disabled: enviando,
      "aria-invalid": vazio === campo,
      "aria-describedby":
        vazio === campo ? `${idDoCampo(campo)}-erro` : undefined,
      onChange: (evento: ChangeEvent<HTMLInputElement>) =>
        atribuir(campo, evento.target.value),
      className: CAMPO,
    }
  }

  const avisoVermelho =
    falha?.tipo === "credencial"
      ? AVISO_DE_CREDENCIAL
      : falha?.tipo === "rede"
        ? AVISO_DE_REDE
        : null

  return (
    <div className="grid altura-minima-da-tela grid-rows-[auto_1fr] bg-background">
      <div className="p-4 menu:p-6">
        <Link
          to="/"
          className="inline-flex rounded-[9px] outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <Marca />
        </Link>
      </div>

      <main className="grid place-items-start justify-center px-4 pb-10 menu:place-items-center menu:pb-24">
        {/* O cartão e a linha do formulário público são um bloco só, para a
            linha ficar colada embaixo do cartão em vez de ir parar no fim da
            página. */}
        <div className="w-full max-w-[400px]">
          <div className="rounded-[16px] border border-border bg-card p-5 shadow-[0_1px_2px_oklch(0.2_0.02_264/0.05),0_4px_16px_oklch(0.2_0.02_264/0.035)] menu:p-7">
            <h1 className="text-[22px] leading-tight font-[650] tracking-[-0.02em]">
              Entrar no painel
            </h1>
            <p className="mt-1.5 mb-5 text-[13px] leading-relaxed text-muted-foreground">
              Acesso restrito à equipe de atendimento.
            </p>

            <form onSubmit={enviar} noValidate>
              {(["usuario", "senha"] as const).map((campo) => (
                <div key={campo} className="mb-4 grid gap-1.5">
                  <Label
                    htmlFor={idDoCampo(campo)}
                    className="text-[13px] font-[550]"
                  >
                    {ROTULOS[campo]}
                  </Label>
                  {campo === "usuario" ? (
                    <Input
                      {...atributos("usuario")}
                      autoComplete="username"
                      autoCapitalize="none"
                      spellCheck={false}
                    />
                  ) : (
                    <Input
                      {...atributos("senha")}
                      ref={senha}
                      type="password"
                      autoComplete="current-password"
                    />
                  )}
                  {vazio === campo ? (
                    <p
                      id={`${idDoCampo(campo)}-erro`}
                      role="alert"
                      className="text-[13px] text-destructive"
                    >
                      Preencha {ROTULOS[campo].toLowerCase()}.
                    </p>
                  ) : null}
                </div>
              ))}

              {esperando ? (
                <BlocoDeEspera
                  texto={
                    falha?.tipo === "ocupado"
                      ? AVISO_DE_OCUPADO
                      : AVISO_DE_TENTATIVAS
                  }
                  restante={restante}
                />
              ) : null}

              {avisoVermelho ? (
                <p
                  role="alert"
                  data-testid="aviso-de-credencial"
                  className="mb-4 text-[13px] leading-relaxed text-destructive"
                >
                  {avisoVermelho}
                </p>
              ) : null}

              <button
                type="submit"
                disabled={enviando || esperando || demonstracao}
                title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
                className={BOTAO_PRINCIPAL}
              >
                {enviando ? (
                  "Entrando…"
                ) : (
                  <>
                    <LogIn aria-hidden="true" className="size-4" />
                    {falha?.tipo === "rede" ? "Tentar novamente" : "Entrar"}
                  </>
                )}
              </button>
            </form>
          </div>

          <p className="mt-4 text-center text-[13px] text-muted-foreground">
            Quer só mandar uma mensagem?{" "}
            <Link
              to="/"
              className="rounded-sm font-[550] text-primary-strong underline-offset-[3px] outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              Use o formulário público
            </Link>
            .
          </p>
        </div>
      </main>
    </div>
  )
}
