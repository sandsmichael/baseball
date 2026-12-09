import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { RouterProvider } from "react-router"
import { Providers } from "@/app/providers"
import { router } from "@/app/router"
import "./index.css"
import { initializeQueryCache } from "./modules/collectables/querySessionCache"

void initializeQueryCache().then(() => createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Providers>
      <RouterProvider router={router} />
    </Providers>
  </StrictMode>,
))
