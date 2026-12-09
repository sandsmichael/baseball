import { Star, Bookmark } from "lucide-react"
import { Navigate, useLocation, useParams, type RouteObject } from "react-router"
import { clearSampleData } from "./storage"
import { page } from "@/app/lazy"
import { ModuleLayout, type NavSection } from "@/components/layout/ModuleLayout"

export const collectablesNav: NavSection[] = [
  { items: [
    { label: "My watchlist", to: "/collectables/watchlist", icon: Bookmark },
  ] },
  { title: "Querries", items: [
    { label: "Query results", to: "/collectables/queries", icon: Star },
  ] },
]

export const collectablesRoutes: RouteObject = {
  path: "collectables",
  loader: () => { clearSampleData(); return null },
  element: <ModuleLayout module="collectables" nav={collectablesNav} />,
  children: [
    { index: true, element: <Navigate to="queries" replace /> },
    { path: "queries", lazy: page(() => import("./ProspectQueries")) },
    { path: "prospects", element: <LegacyRedirect to="/collectables/queries" /> },
    { path: "watchlist", lazy: page(() => import("./Watchlists")) },
    { path: "watchlist/:id", lazy: page(() => import("../research/pages/ProspectProfile")) },
    { path: "prospects/watchlist", element: <LegacyRedirect to="/collectables/watchlist" /> },
    { path: "prospects/watchlist/:id", element: <LegacyRedirect to="/collectables/watchlist" /> },
    { path: "prospects/top100", element: <LegacyRedirect to="/collectables/prospects" /> },
    { path: "prospects/scatter", element: <LegacyRedirect to="/collectables/queries" /> },
    { path: "price-scatter", element: <LegacyRedirect to="/collectables/queries" /> },
    { path: "prospect-auctions", element: <AuctionQueryRedirect /> },
    { path: "queue", element: <Navigate to="/collectables/watchlist?list=cards" replace /> },
  ],
}

function LegacyRedirect({ to }: { to: string }) {
  const { search } = useLocation()
  const { id } = useParams()
  return <Navigate to={`${to}${id ? `/${encodeURIComponent(id)}` : ""}${search}`} replace />
}

function AuctionQueryRedirect() {
  const { search } = useLocation()
  const params = new URLSearchParams(search)
  params.set("query", "fv45")
  return <Navigate to={`/collectables/queries?${params}`} replace />
}
