import { describe, expect, it } from "vitest"

import {
  PORTA_API_PADRAO,
  PORTA_FRONTEND_PADRAO,
  lerPortasDoEnv,
  resolverPortas,
} from "./portas"

const ENV_DO_WORKTREE = `
COMPOSE_PROJECT_NAME=triagem-t2
API_PORT=8002
FRONTEND_PORT=5175
POSTGRES_PASSWORD=troque-esta-senha-local
IA_CLIENTE=falso
`

describe("portas por worktree", () => {
  it("usa os padrões sem .env e sem variáveis de ambiente", () => {
    expect(resolverPortas({})).toEqual({
      frontend: PORTA_FRONTEND_PADRAO,
      api: PORTA_API_PADRAO,
    })
  })

  it("lê as portas do .env do backend", () => {
    expect(resolverPortas({}, ENV_DO_WORKTREE)).toEqual({ frontend: 5175, api: 8002 })
  })

  it("dá precedência ao ambiente do processo", () => {
    const portas = resolverPortas({ FRONTEND_PORT: "5180" }, ENV_DO_WORKTREE)

    expect(portas).toEqual({ frontend: 5180, api: 8002 })
  })

  it("ignora valores inválidos e volta ao padrão", () => {
    const portas = resolverPortas({ FRONTEND_PORT: "abc", API_PORT: "0" })

    expect(portas).toEqual({ frontend: PORTA_FRONTEND_PADRAO, api: PORTA_API_PADRAO })
  })

  it("aproveita só as chaves de porta, nunca segredos do backend", () => {
    expect(lerPortasDoEnv(ENV_DO_WORKTREE)).toEqual({
      API_PORT: "8002",
      FRONTEND_PORT: "5175",
    })
  })
})

describe("escrita do .env aceita pelo Compose", () => {
  it.each([
    ['API_PORT="8002"', 8002],
    ["API_PORT='8002'", 8002],
    ["API_PORT=8002 # Terminal 2", 8002],
    ['API_PORT="8002" # Terminal 2', 8002],
    ["export API_PORT=8002", 8002],
    ["  API_PORT = 8002  ", 8002],
  ])("lê a porta de %j", (linha, esperado) => {
    expect(resolverPortas({}, linha).api).toBe(esperado)
  })

  it.each([
    ["API_PORT=", PORTA_API_PADRAO],
    ["API_PORT=oito-mil", PORTA_API_PADRAO],
    ["API_PORT=70000", PORTA_API_PADRAO],
    ["API_PORT=-1", PORTA_API_PADRAO],
    ["API_PORT=80 02", PORTA_API_PADRAO],
    ["# API_PORT=8002", PORTA_API_PADRAO],
  ])("volta ao padrão em %j", (linha, esperado) => {
    expect(resolverPortas({}, linha).api).toBe(esperado)
  })

  it("não confunde chaves parecidas", () => {
    expect(lerPortasDoEnv("POSTGRES_PORT=5442\nAPI_PORTA=9999")).toEqual({})
  })
})

describe("fim de linha do arquivo", () => {
  const PORTAS = ["API_PORT=8002", "FRONTEND_PORT=5175"]

  it.each([
    ["LF", "\n"],
    ["CRLF", "\r\n"],
    ["CR", "\r"],
  ])("mantém as duas portas com %s", (_nome, quebra) => {
    const env = PORTAS.join(quebra) + quebra

    expect(resolverPortas({}, env)).toEqual({ frontend: 5175, api: 8002 })
  })

  it("mantém as duas portas com CRLF, aspas e comentário juntos", () => {
    const env = 'API_PORT="8002" # Terminal 2\r\nFRONTEND_PORT=5175 # Terminal 2\r\n'

    expect(resolverPortas({}, env)).toEqual({ frontend: 5175, api: 8002 })
  })

  it("não resolve interpolação do Compose e cai no padrão de forma visível", () => {
    const portas = resolverPortas({}, "API_PORT=${PORTA_API_LOCAL:-8002}\n")

    expect(portas.api).toBe(PORTA_API_PADRAO)
  })
})

describe("marca de ordem de byte no início do arquivo", () => {
  const BOM = "\ufeff"

  it.each([
    ["LF", "\n"],
    ["CRLF", "\r\n"],
  ])("preserva a primeira porta do arquivo com BOM e %s", (_nome, quebra) => {
    const env = BOM + ["API_PORT=8002", "FRONTEND_PORT=5175"].join(quebra) + quebra

    expect(resolverPortas({}, env)).toEqual({ frontend: 5175, api: 8002 })
  })

  it("preserva FRONTEND_PORT quando ela é a primeira do arquivo", () => {
    const env = BOM + "FRONTEND_PORT=5175\r\nAPI_PORT=8002\r\n"

    expect(resolverPortas({}, env)).toEqual({ frontend: 5175, api: 8002 })
  })

  it("lê a única chave de um arquivo que começa com BOM", () => {
    expect(lerPortasDoEnv(`${BOM}API_PORT=8002`)).toEqual({ API_PORT: "8002" })
  })
})
