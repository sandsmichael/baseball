import { ChevronDown, Menu, type LucideIcon } from "lucide-react"
import { useState } from "react"
import { NavLink, Outlet } from "react-router"
import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { moduleById, type ModuleId } from "@/lib/modules"
import { cn } from "@/lib/utils"

export interface NavItem {
  label: string
  to: string
  icon: LucideIcon
  /** Match the path exactly (use for index routes). */
  end?: boolean
}

export interface NavSection {
  title?: string
  collapsible?: boolean
  items: NavItem[]
}

interface ModuleLayoutProps {
  module: ModuleId
  nav: NavSection[]
}

function SidebarNav({ nav, onNavigate }: { nav: NavSection[]; onNavigate?: () => void }) {
  return (
    <nav className="flex flex-col gap-5 p-3">
      {nav.map((section, i) => {
        const Container = section.collapsible ? "details" : "div"
        return <Container key={section.title ?? i} {...(section.collapsible ? { open: true } : {})} className="group flex flex-col gap-0.5">
          {section.title && (
            section.collapsible
              ? <summary className="mb-1 flex cursor-pointer list-none items-center justify-between px-2.5 text-xs font-medium text-muted-foreground">{section.title}<ChevronDown className="size-3 transition-transform group-not-open:-rotate-90" /></summary>
              : <div className="px-2.5 pb-1 text-xs font-medium text-muted-foreground">{section.title}</div>
          )}
          {section.items.map(({ label, to, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={onNavigate}
              className={({ isActive }) =>
                cn(
                  "flex min-h-8 items-center gap-2.5 rounded-md px-2.5 py-1 text-sm text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                  isActive && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
                )
              }
            >
              <Icon className="size-4 shrink-0" />
              {label}
            </NavLink>
          ))}
        </Container>
      })}
    </nav>
  )
}

/** Per-module layout: sidebar on md+, slide-out sheet on small screens. */
export function ModuleLayout({ module, nav }: ModuleLayoutProps) {
  const info = moduleById(module)
  const ModuleIcon = info.icon
  const [open, setOpen] = useState(false)

  const header = (
    <div className="flex items-center gap-2 px-5 pt-5 pb-1">
      <ModuleIcon className="size-4 text-primary" />
      <span className="text-sm font-semibold">{info.name}</span>
    </div>
  )

  return (
    <div className="flex flex-1">
      <aside className="sticky top-14 hidden h-[calc(100svh-3.5rem)] w-60 shrink-0 border-r bg-sidebar md:block">
        <ScrollArea className="h-full">
          {header}
          <SidebarNav nav={nav} />
        </ScrollArea>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex h-11 items-center gap-2 border-b px-4 md:hidden">
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon-sm" aria-label="Open navigation">
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-72 gap-0 bg-sidebar p-0">
              <SheetHeader className="sr-only">
                <SheetTitle>{info.name} navigation</SheetTitle>
              </SheetHeader>
              {header}
              <SidebarNav nav={nav} onNavigate={() => setOpen(false)} />
            </SheetContent>
          </Sheet>
          <ModuleIcon className="size-4 text-primary" />
          <span className="text-sm font-medium">{info.name}</span>
        </div>
        <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
