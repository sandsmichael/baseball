import { ArrowRight } from "lucide-react"
import { Link } from "react-router"
import { PRODUCT_NAME } from "@/components/layout/Logo"
import { Badge } from "@/components/ui/badge"
import { MODULES, type ModuleInfo } from "@/lib/modules"
import { cn } from "@/lib/utils"

const SOURCES = ["FanGraphs", "Baseball Savant", "Baseball-Reference", "MLB Stats API", "Yahoo Fantasy"]

function ModuleCard({ module: m }: { module: ModuleInfo }) {
  const Icon = m.icon
  const soon = m.status === "soon"
  return (
    <Link
      to={m.path}
      className={cn(
        "group relative flex flex-col rounded-2xl border bg-card p-6 text-card-foreground shadow-xs transition-all",
        "hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
        soon && "bg-muted/30 hover:border-border hover:shadow-xs",
      )}
    >
      <div className="flex items-start justify-between">
        <div
          className={cn(
            "flex size-11 items-center justify-center rounded-xl",
            soon ? "bg-muted text-muted-foreground" : "bg-primary/10 text-primary",
          )}
        >
          <Icon className="size-5" />
        </div>
        {soon && <Badge variant="secondary">Coming soon</Badge>}
      </div>

      <h2 className="mt-5 text-lg font-semibold tracking-tight">{m.name}</h2>
      <p className="mt-0.5 text-sm font-medium text-muted-foreground">{m.tagline}</p>
      <p className="mt-3 text-sm leading-relaxed text-muted-foreground">{m.description}</p>

      <ul className="mt-5 flex flex-wrap gap-1.5">
        {m.highlights.map((h) => (
          <li key={h} className="rounded-md border bg-background px-2 py-0.5 text-xs text-muted-foreground">
            {h}
          </li>
        ))}
      </ul>

      <div
        className={cn(
          "mt-auto flex items-center gap-1.5 pt-6 text-sm font-medium",
          soon ? "text-muted-foreground" : "text-primary",
        )}
      >
        {soon ? "Preview" : `Open ${m.name}`}
        <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
      </div>
    </Link>
  )
}

export default function Landing() {
  return (
    <div className="relative flex flex-1 flex-col overflow-hidden">
      {/* Subtle backdrop: faint grid fading out from the top. */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-[520px] bg-[linear-gradient(to_right,var(--border)_1px,transparent_1px),linear-gradient(to_bottom,var(--border)_1px,transparent_1px)] bg-size-[48px_48px] mask-[radial-gradient(ellipse_70%_60%_at_50%_0%,#000_40%,transparent_100%)] opacity-60"
      />

      <section className="relative mx-auto w-full max-w-6xl px-4 pt-16 pb-12 sm:px-6 sm:pt-24 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-sm font-medium text-primary">Baseball, end to end</p>
          <h1 className="mt-3 text-4xl font-semibold tracking-tight sm:text-5xl">{PRODUCT_NAME}</h1>
          <p className="mt-4 text-lg leading-relaxed text-muted-foreground">
            Research every player and season since 1871, run your fantasy leagues, and prepare for the draft —
            all from one fast, local data store.
          </p>
        </div>
      </section>

      <section className="relative mx-auto w-full max-w-6xl px-4 pb-16 sm:px-6 lg:px-8">
        <div className="grid gap-5 md:grid-cols-3">
          {MODULES.map((m) => (
            <ModuleCard key={m.id} module={m} />
          ))}
        </div>
      </section>

      <footer className="relative mt-auto border-t">
        <div className="mx-auto flex w-full max-w-6xl flex-col gap-2 px-4 py-6 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <span>{PRODUCT_NAME}</span>
          <span>Data from {SOURCES.join(" · ")}</span>
        </div>
      </footer>
    </div>
  )
}
