import { Route, Routes } from "react-router"

import { Detalhe } from "@/paginas/detalhe"
import { FormularioPublico } from "@/paginas/formulario-publico"
import { NaoEncontrada } from "@/paginas/nao-encontrada"
import { Painel } from "@/paginas/painel"

export function App() {
  return (
    <Routes>
      <Route path="/" element={<FormularioPublico />} />
      <Route path="/painel" element={<Painel />} />
      <Route path="/painel/:id" element={<Detalhe />} />
      <Route path="*" element={<NaoEncontrada />} />
    </Routes>
  )
}

export default App
