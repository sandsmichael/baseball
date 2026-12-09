import { BarChart3, ClipboardList, LayoutDashboard, Search, Swords, Trophy } from "lucide-react"
import { Navigate, type RouteObject } from "react-router"
import { page } from "@/app/lazy"
import { ModuleLayout, type NavSection } from "@/components/layout/ModuleLayout"

export const fantasyNav: NavSection[] = [
  {
    items: [
      { label: "Dashboard", to: "/fantasy", icon: LayoutDashboard, end: true },
      { label: "Matchups", to: "/fantasy/matchups", icon: Swords },
      { label: "Leagues", to: "/fantasy/leagues", icon: Trophy },
      { label: "Projections", to: "/fantasy/projections", icon: BarChart3 },
      { label: "Players", to: "/fantasy/players", icon: Search },
    ],
  },
  { title: "Draft prep", items: [{ label: "Draft", to: "/fantasy/draft", icon: ClipboardList }] },
]

export const fantasyRoutes: RouteObject = {
  path: "fantasy",
  element: <ModuleLayout module="fantasy" nav={fantasyNav} />,
  children: [
    { index: true, lazy: page(() => import("./pages/Dashboard")) },
    { path: "matchups", lazy: page(() => import("./pages/Matchups")) },
    { path: "leagues", lazy: page(() => import("./pages/Leagues")) },
    {
      path: "leagues/:leagueId",
      lazy: page(() => import("./pages/LeagueLayout")),
      children: [
        { index: true, element: <Navigate to="roster" replace /> },
        { path: "roster", lazy: page(() => import("./pages/league/Roster")) },
        { path: "lineup", lazy: page(() => import("./pages/league/Lineup")) },
        { path: "standings", lazy: page(() => import("./pages/league/Standings")) },
        { path: "matchup", lazy: page(() => import("./pages/league/Matchup")) },
        { path: "waivers", lazy: page(() => import("./pages/league/Waivers")) },
        { path: "transactions", lazy: page(() => import("./pages/league/Transactions")) },
      ],
    },
    { path: "projections", lazy: page(() => import("./pages/Projections")) },
    { path: "players", lazy: page(() => import("./pages/Players")) },
    { path: "draft/:legacy", element: <Navigate to="/fantasy/draft" replace /> },
    {
      path: "draft",
      lazy: page(() => import("./pages/DraftLayout")),

    },
  ],
}
