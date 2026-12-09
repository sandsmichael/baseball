import { BarChart3, Gem, Trophy, type LucideIcon } from "lucide-react"

export type ModuleId = "research" | "fantasy" | "collectables"

export interface ModuleInfo {
  id: ModuleId
  name: string
  path: string
  icon: LucideIcon
  tagline: string
  description: string
  highlights: string[]
  status: "live" | "soon"
}

export const MODULES: ModuleInfo[] = [
  {
    id: "research",
    name: "Research",
    path: "/research",
    icon: BarChart3,
    tagline: "Stats, leaderboards and Statcast",
    description:
      "Player and team stats, sortable leaderboards, Statcast quality-of-contact and pitch data, with history back to 1871.",
    highlights: ["Player profiles", "Batting & pitching leaderboards", "Statcast", "1871 – present"],
    status: "live",
  },
  {
    id: "fantasy",
    name: "Fantasy",
    path: "/fantasy",
    icon: Trophy,
    tagline: "Yahoo leagues and draft prep",
    description:
      "Manage every Yahoo league in one place — rosters, lineups, matchups and waivers — plus projections, ADP and draft value.",
    highlights: ["All leagues dashboard", "Lineups & waivers", "Matchups", "Draft rankings & ADP"],
    status: "live",
  },
  {
    id: "collectables",
    name: "Collectables",
    path: "/collectables",
    icon: Gem,
    tagline: "Card searches and watchlists",
    description: "Track prospects, compare card prices, and find live eBay listings.",
    highlights: ["Prospect watchlist", "Card prices", "Live eBay listings"],
    status: "live",
  },
]

export const moduleById = (id: ModuleId) => MODULES.find((m) => m.id === id)!
