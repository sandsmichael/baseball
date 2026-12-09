import { NavLink } from "react-router"
import { cn } from "@/lib/utils"

export interface RouteTab {
  label: string
  /** Relative (e.g. "roster") or absolute path. */
  to: string
  end?: boolean
}

/** Underline-style tab bar whose tabs are routes (deep-linkable). Pair with nested routes + <Outlet/>. */
export function RouteTabs({ tabs, className }: { tabs: RouteTab[]; className?: string }) {
  return (
    <nav className={cn("-mb-px flex gap-1 overflow-x-auto border-b", className)}>
      {tabs.map((t) => (
        <NavLink
          key={t.to}
          to={t.to}
          end={t.end}
          className={({ isActive }) =>
            cn(
              "border-b-2 border-transparent px-3 py-2 text-sm whitespace-nowrap text-muted-foreground transition-colors hover:text-foreground",
              isActive && "border-primary font-medium text-foreground",
            )
          }
        >
          {t.label}
        </NavLink>
      ))}
    </nav>
  )
}
