import { Outlet } from "react-router"
import { Logo } from "./Logo"
import { ModuleSwitcher } from "./ModuleSwitcher"
import { ThemeToggle } from "./ThemeToggle"

export const TOP_BAR_HEIGHT = "3.5rem"

/** Root layout: sticky top bar (logo, module switcher, theme toggle) + routed content. */
export function AppShell() {
  return (
    <div className="flex min-h-svh flex-col bg-background">
      <header className="sticky top-0 z-40 h-14 border-b bg-background/85 backdrop-blur supports-backdrop-filter:bg-background/70">
        <div className="flex h-full items-center gap-3 px-4 sm:px-6">
          <Logo />
          <div aria-hidden className="mx-1 hidden h-5 w-px bg-border sm:block" />
          <ModuleSwitcher />
          <div className="ml-auto flex items-center gap-1">
            <ThemeToggle />
          </div>
        </div>
      </header>
      <div className="flex flex-1 flex-col">
        <Outlet />
      </div>
    </div>
  )
}
