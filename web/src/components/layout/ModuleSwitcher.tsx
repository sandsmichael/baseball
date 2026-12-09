import { NavLink } from "react-router"
import { Badge } from "@/components/ui/badge"
import { MODULES } from "@/lib/modules"
import { cn } from "@/lib/utils"

/** Top-bar links between the three modules. */
export function ModuleSwitcher({ className }: { className?: string }) {
  return (
    <nav className={cn("flex items-center gap-1", className)} aria-label="Modules">
      {MODULES.map(({ id, name, path, icon: Icon, status }) => (
        <NavLink
          key={id}
          to={path}
          className={({ isActive }) =>
            cn(
              "inline-flex h-8 items-center gap-2 rounded-md px-2.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
              isActive && "bg-muted text-foreground",
            )
          }
        >
          <Icon className="size-4" />
          <span className="hidden sm:inline">{name}</span>
          {status === "soon" && (
            <Badge variant="outline" className="hidden h-4 px-1 text-[10px] lg:inline-flex">
              Soon
            </Badge>
          )}
        </NavLink>
      ))}
    </nav>
  )
}
