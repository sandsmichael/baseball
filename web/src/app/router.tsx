import { createBrowserRouter } from "react-router"
import { AppShell } from "@/components/layout/AppShell"
import { collectablesRoutes } from "@/modules/collectables/routes"
import { fantasyRoutes } from "@/modules/fantasy/routes"
import { researchRoutes } from "@/modules/research/routes"
import Landing from "@/pages/Landing"
import NotFound from "@/pages/NotFound"
import RouteError from "@/pages/RouteError"

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppShell />,
    errorElement: <RouteError />,
    hydrateFallbackElement: <div className="min-h-svh bg-background" />,
    children: [
      { index: true, element: <Landing /> },
      researchRoutes,
      fantasyRoutes,
      collectablesRoutes,
      { path: "*", element: <NotFound /> },
    ],
  },
], { basename: import.meta.env.BASE_URL })
