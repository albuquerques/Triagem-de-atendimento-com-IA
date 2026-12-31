import "@testing-library/jest-dom/vitest"

import { cleanup } from "@testing-library/react"
import { afterEach } from "vitest"

// O jsdom não implementa `ResizeObserver`, que todo navegador tem há anos. A
// faixa da demonstração usa um para medir a própria altura; sem este substituto
// a tela quebraria no teste por falta do ambiente, e não por defeito dela. Ele
// não mede nada: no jsdom todo elemento tem altura zero de qualquer jeito.
class ObservadorDeTamanho implements ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

globalThis.ResizeObserver ??= ObservadorDeTamanho

afterEach(() => {
  cleanup()
})
