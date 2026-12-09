import WatchlistRedirect from "./pages/WatchlistRedirect"
import { Globe2, ArrowLeftRight, BarChart3, Database, ListOrdered, LayoutDashboard, Radar, Shield, TrendingDown, TrendingUp, Users } from "lucide-react"
import { Navigate, type RouteObject } from "react-router"
import { page } from "@/app/lazy"
import { ModuleLayout, type NavSection } from "@/components/layout/ModuleLayout"

export const researchNav: NavSection[] = [
  { items: [{ label: "Overview", to: "/research", icon: LayoutDashboard, end: true }] },
  {
    title: "Stats",
    items: [
      { label: "Leaderboards", to: "/research/leaderboards", icon: BarChart3 },
      { label: "Teams", to: "/research/teams", icon: Shield },
      { label: "Players", to: "/research/players", icon: Users },
      { label: "Percentiles", to: "/research/percentiles", icon: BarChart3 },
      { label: "Offseason", to: "/research/offseason", icon: Globe2 },
      { label: "Compare players", to: "/research/compare", icon: ArrowLeftRight },
      { label: "Statcast", to: "/research/statcast", icon: Radar },
    ],
  },
  { items: [{ label: "Prospects", to: "/research/prospects", icon: ListOrdered }] },
  { title: "Quant Research", collapsible: true, items: [
    { label: "Breakout Candidates", to: "/research/quant/breakout", icon: TrendingUp },
    { label: "Regression Risk", to: "/research/quant/regression", icon: TrendingDown },
  ] },
  { title: "System", items: [{ label: "Data", to: "/research/data", icon: Database }] },
]

export const researchRoutes: RouteObject = {
  path: "research",
  element: <ModuleLayout module="research" nav={researchNav} />,
  children: [
    { index: true, lazy: page(() => import("./pages/Overview")) },
    { path: "prospects", element: <Navigate to="rankings" replace /> },
    { path: "prospects/watchlist", element: <WatchlistRedirect /> },
    { path: "prospects/watchlist/:id", element: <WatchlistRedirect /> },
    { path: "prospects/players/:id", lazy: page(() => import("./pages/ProspectProfile")) },
    { path: "prospects/:view", lazy: page(() => import("./pages/Prospects")) },
    { path: "quant/:study", lazy: page(() => import("./pages/QuantStudy")) },
    { path: "compare", lazy: page(() => import("./pages/Compare")) },
    { path: "percentiles", lazy: page(() => import("./pages/Percentiles")) },
    { path: "players", lazy: page(() => import("./pages/Players")) },
    { path: "players/:id", lazy: page(() => import("./pages/PlayerProfile")) },
    {
      path: "leaderboards",
      lazy: page(() => import("./pages/Leaderboards")),
      children: [
        { index: true, element: <Navigate to="batting" replace /> },
        { path: "batting", lazy: page(() => import("./pages/leaderboards/Batting")) },
        { path: "pitching", lazy: page(() => import("./pages/leaderboards/Pitching")) },
        { path: "projections", element: <Navigate to="../batting?group=projections" replace /> },
      ],
    },
    { path: "offseason", lazy: page(() => import("./pages/Offseason")) },
    { path: "teams", lazy: page(() => import("./pages/Teams")) },
    { path: "statcast", lazy: page(() => import("./pages/Statcast")) },
    { path: "data", lazy: page(() => import("./pages/Data")) },
    { path: "data/:source/:dataset", lazy: page(() => import("./pages/DatasetExplorer")) },
  ],
}
