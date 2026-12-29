import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { RouterProvider, createBrowserRouter } from "react-router"

import "./index.css"
import { ROTAS } from "./App.tsx"

const roteador = createBrowserRouter(ROTAS)

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <RouterProvider router={roteador} />
  </StrictMode>
)
