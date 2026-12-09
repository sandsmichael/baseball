import { useQueryClient } from "@tanstack/react-query"
import { FlaskConical, KeyRound, RotateCw } from "lucide-react"
import type { ReactNode } from "react"
import { ErrorState } from "@/components/data/ErrorState"
import { LoadingState } from "@/components/data/LoadingState"
import { Button } from "@/components/ui/button"
import { errorText } from "@/lib/api"
import { cn } from "@/lib/utils"
import { mockEnabled, useHealth } from "../api"

const STEPS: { title: string; body: ReactNode }[] = [
  {
    title: "Create a Yahoo app",
    body: (
      <>
        At <span className="font-medium text-foreground">developer.yahoo.com</span>, create an app with Fantasy Sports
        read/write access.
      </>
    ),
  },
  {
    title: "Add the credentials",
    body: (
      <>
        Save the consumer key and secret as <Code>secrets/yahoo_oauth.json</Code> in the project root.
      </>
    ),
  },
  {
    title: "Restart the API",
    body: (
      <>
        Run <Code>sudo systemctl restart baseball-api</Code>. The first request completes OAuth and stores a refresh
        token, so later restarts need no browser.
      </>
    ),
  },
]

function Code({ children }: { children: ReactNode }) {
  return <code className="rounded bg-muted px-1 py-0.5 font-mono text-[0.8em] text-foreground">{children}</code>
}

/** Setup state shown wherever Yahoo is required but not configured (or auth failed). */
export function YahooSetup({ compact, error, message, className }: { compact?: boolean; error?: unknown; message?: string; className?: string }) {
  const qc = useQueryClient()
  const recheck = () => {
    void qc.invalidateQueries({ queryKey: ["health"] })
    void qc.invalidateQueries({ queryKey: ["fantasy"] })
  }
  return (
    <div className={cn("rounded-xl border border-dashed bg-card/50", compact ? "p-5" : "p-6 sm:p-8", className)}>
      <div className={cn("mx-auto flex flex-col gap-5", compact ? "max-w-xl" : "max-w-2xl")}>
        <div className="flex items-start gap-3">
          <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <KeyRound className="size-5" />
          </div>
          <div className="space-y-1">
            <h2 className="text-base font-semibold">Connect your Yahoo account</h2>
            <p className="text-sm text-muted-foreground">
              {error
                ? errorText(error)
                : message ?? "League management needs Yahoo Fantasy API credentials on the server. Draft rankings, projections and targets work without them."}
            </p>
          </div>
        </div>
        {!compact && (
          <ol className="grid gap-3 sm:grid-cols-3">
            {STEPS.map((s, i) => (
              <li key={s.title} className="rounded-lg border bg-background p-3">
                <div className="mb-1 flex items-center gap-2 text-sm font-medium">
                  <span className="tabular flex size-5 items-center justify-center rounded-full bg-muted text-xs">
                    {i + 1}
                  </span>
                  {s.title}
                </div>
                <p className="text-xs leading-relaxed text-muted-foreground">{s.body}</p>
              </li>
            ))}
          </ol>
        )}
        {compact && (
          <p className="text-xs text-muted-foreground">
            Place <Code>yahoo_oauth.json</Code> in <Code>secrets/</Code> and restart <Code>baseball-api</Code>.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={recheck}>
            <RotateCw />
            Check again
          </Button>
          {import.meta.env.DEV && (
            <Button variant="ghost" size="sm" asChild>
              <a href="?mock=1">
                <FlaskConical />
                Preview with mock data
              </a>
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}

/** Renders children only when Yahoo is configured; otherwise the setup state. */
export function YahooGate({ children, compact, message }: { children: ReactNode; compact?: boolean; message?: string }) {
  const health = useHealth()
  if (health.isPending) return <LoadingState variant="cards" />
  if (health.isError) return <ErrorState error={health.error} title="API unavailable" onRetry={() => void health.refetch()} />
  if (!health.data.yahoo_configured) return <YahooSetup compact={compact} message={message} />
  return (
    <>
      {mockEnabled() && <MockBanner />}
      {children}
    </>
  )
}

function MockBanner() {
  return (
    <div className="mb-4 flex items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-900 dark:text-amber-200">
      <FlaskConical className="size-3.5" />
      <span>
        <strong className="font-semibold">Mock data</strong> — Yahoo endpoints are served from dev fixtures. Actions are
        simulated.
      </span>
      <a href="?mock=0" className="ml-auto font-medium underline underline-offset-2">
        Exit
      </a>
    </div>
  )
}
