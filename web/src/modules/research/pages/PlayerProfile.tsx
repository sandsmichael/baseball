import { ArrowLeft, ExternalLink, UserRound } from "lucide-react"
import { useMemo, useState } from "react"
import { Link, useParams } from "react-router"
import { columnsFromMeta, normalizeFormat, type ApiColumn } from "@/components/data/columns"
import { EmptyState } from "@/components/data/EmptyState"
import { ErrorState } from "@/components/data/ErrorState"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ApiError } from "@/lib/api"
import { usePlayer, useProjectionSystems, type PlayerProfile as Profile, type StatRow, type StatTable } from "../api"
import { SeasonLineChart } from "../components/charts"
import { Segmented } from "../components/controls"
import {
  battingTotals,
  chartableColumns,
  columnGroups,
  pickColumns,
  pitchingTotals,
  withOps,
  withStatcast,
  type ColumnGroup,
} from "../components/profile"
import { PlayerVisuals, isPitcher } from "../components/PlayerVisuals"
import { PlayerSeasonHistory } from "../components/PlayerSeasonHistory"
import { SeasonTable } from "../components/SeasonTable"
import { ageFrom, fmtDate, num, useParam } from "../lib"

import { StatScale, useStatScale } from "../components/StatScale"

type TabKey = "history" | "batting" | "pitching" | "statcast" | "projections"

export default function PlayerProfile() {
  const { id } = useParams()
  const [system, setSystem] = useParam("system", "steamer")
  const query = usePlayer(id, system)

  if (query.isPending) return <ProfileSkeleton />
  if (query.isError && !query.data) {
    if (query.error instanceof ApiError && (query.error.status === 404 || query.error.status === 422))
      return (
        <EmptyState
          icon={UserRound}
          title="Player not found"
          description={`There is no player with id ${id}.`}
          action={
            <Button asChild variant="outline" size="sm">
              <Link to="/research/players">Search players</Link>
            </Button>
          }
        />
      )
    return <ErrorState error={query.error} title="Couldn't load player" onRetry={() => void query.refetch()} />
  }
  return <ProfileView key={id} p={query.data} system={system} setSystem={setSystem} fetching={query.isFetching} />
}

function ProfileView({
  p,
  system,
  setSystem,
  fetching,
}: {
  p: Profile
  system: string
  setSystem: (s: string) => void
  fetching: boolean
}) {
  const [scale] = useStatScale()
  const batting = useMemo(() => withStatcast(scale === "raw" ? withOps(p.batting) : p.batting, p.statcast_batting), [p.batting, p.statcast_batting, scale])
  const pitcherFirst = isPitcher(p)
  const hasBat = !pitcherFirst && batting.rows.length > 0
  const hasPit = pitcherFirst && p.pitching.rows.length > 0
  const hasStatcast = (pitcherFirst ? p.statcast_pitching : p.statcast_batting).rows.length > 0
  const tabs: { key: TabKey; label: string }[] = [
    { key: "history", label: "Career history" },
    ...(hasPit ? [{ key: "pitching" as const, label: "Pitching" }] : []),
    ...(hasBat ? [{ key: "batting" as const, label: "Batting" }] : []),
    ...(hasStatcast ? [{ key: "statcast" as const, label: "Statcast" }] : []),
    { key: "projections", label: "Projections" },
  ]
  const [requestedTab, setTab] = useParam("tab", tabs[0].key)
  const tab = tabs.some(t => t.key === requestedTab) ? requestedTab : tabs[0].key

  return (
    <>
      <Link
        to="/research/players"
        className="mb-4 inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-3.5" /> Players
      </Link>
      <div className="mb-4"><Button asChild variant="outline" size="sm"><Link to={`/research/compare?players=${p.ids.IDfg ?? p.ids.mlbam_id}`}>Compare this player</Link></Button></div>
      <ProfileHeader p={p} />

      <PlayerVisuals p={p} pitcher={pitcherFirst} />
      {tab !== "history" && <StatScale profile />}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList variant="line" className="mb-3 w-full justify-start overflow-x-auto border-b pb-0">
          {tabs.map((t) => (
            <TabsTrigger key={t.key} value={t.key} className="flex-none px-3">
              {t.label}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="history">
          <PlayerSeasonHistory id={String(p.ids.IDfg ?? p.ids.mlbam_id)} pitcher={pitcherFirst} onlyKind={pitcherFirst ? "pit" : "bat"} />
        </TabsContent>
        {hasBat && (
          <TabsContent value="batting">
            <SeasonsPanel table={batting} kind="bat" totals={scale === "raw" && p.career.batting ? battingTotals(p.career.batting) : null} />
          </TabsContent>
        )}
        {hasPit && (
          <TabsContent value="pitching">
            <SeasonsPanel
              table={p.pitching}
              kind="pit"
              totals={scale === "raw" && p.career.pitching ? pitchingTotals(p.career.pitching, p.pitching.rows) : null}
            />
          </TabsContent>
        )}
        {hasStatcast && (
          <TabsContent value="statcast" className="space-y-6">
            {!pitcherFirst && p.statcast_batting.rows.length > 0 && <SimpleSection title="Statcast batting" table={p.statcast_batting} />}
            {pitcherFirst && p.statcast_pitching.rows.length > 0 && (
              <SimpleSection title="Statcast pitching" table={p.statcast_pitching} />
            )}
          </TabsContent>
        )}
        <TabsContent value="projections">
          <ProjectionsPanel p={p} pitcher={pitcherFirst} system={system} setSystem={setSystem} fetching={fetching} />
        </TabsContent>
      </Tabs>
    </>
  )
}

function Headshot({ mlbam, name }: { mlbam: number | null; name: string }) {
  const [failed, setFailed] = useState(false)
  const initials = name
    .split(" ")
    .map((w) => w[0])
    .slice(0, 2)
    .join("")
  if (!mlbam || failed)
    return (
      <div className="flex size-20 shrink-0 items-center justify-center rounded-xl bg-muted text-xl font-semibold text-muted-foreground">
        {initials}
      </div>
    )
  return (
    <img
      src={`https://img.mlbstatic.com/mlb-photos/image/upload/d_people:generic:headshot:67:current.png/w_160,q_auto:best/v1/people/${mlbam}/headshot/67/current`}
      alt=""
      onError={() => setFailed(true)}
      className="size-20 shrink-0 rounded-xl bg-muted object-cover object-center"
    />
  )
}

function lastTeam(p: Profile): { team: string; season: number } | null {
  const rows = (isPitcher(p) ? p.pitching : p.batting).rows
  let best: { team: string; season: number } | null = null
  for (const r of rows) {
    const s = num(r.Season)
    if (s !== null && typeof r.Team === "string" && (!best || s > best.season)) best = { team: r.Team, season: s }
  }
  return best
}

function ProfileHeader({ p }: { p: Profile }) {
  const { bio, ids } = p
  const team = lastTeam(p)
  const age = ageFrom(bio.birth_date, bio.active ? null : bio.last_played)
  const born = [bio.birth_city, bio.birth_state, bio.birth_country].filter(Boolean).join(", ")
  const facts: [string, string][] = [
    ["Age", age !== null ? `${age}${bio.active ? "" : " (final season)"}` : "—"],
    ["Born", [fmtDate(bio.birth_date), born].filter((s) => s && s !== "—").join(" · ") || "—"],
    ["Ht / Wt", [bio.height, bio.weight ? `${bio.weight} lb` : null].filter(Boolean).join(" · ") || "—"],
    ["Debut", fmtDate(bio.debut)],
    ...(bio.active ? [] : ([["Last game", fmtDate(bio.last_played)]] as [string, string][])),
  ]
  const links: [string, string][] = [
    ...(ids.IDfg ? ([["FanGraphs", `https://www.fangraphs.com/players/x/${ids.IDfg}`]] as [string, string][]) : []),
    ...(ids.bbref_id
      ? ([
          ["Baseball-Reference", `https://www.baseball-reference.com/players/${ids.bbref_id[0]}/${ids.bbref_id}.shtml`],
        ] as [string, string][])
      : []),
    ...(ids.mlbam_id
      ? ([["Savant", `https://baseballsavant.mlb.com/savant-player/${ids.mlbam_id}`]] as [string, string][])
      : []),
  ]

  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start">
      <Headshot mlbam={ids.mlbam_id} name={p.name} />
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-semibold tracking-tight">{p.name}</h1>
          {bio.position && <Badge>{bio.position}</Badge>}
          {(bio.bats || bio.throws) && (
            <Badge variant="outline">
              {isPitcher(p) ? `Throws ${bio.throws ?? "?"}` : `B/T ${bio.bats ?? "?"}/${bio.throws ?? "?"}`}
            </Badge>
          )}
          {team && (
            <Badge variant="secondary" className="tabular">
              {team.team} · {team.season}
            </Badge>
          )}
          {bio.active ? (
            <Badge variant="outline" className="border-emerald-500/40 text-emerald-700 dark:text-emerald-400">
              Active
            </Badge>
          ) : (
            <Badge variant="outline" className="text-muted-foreground">
              Retired
            </Badge>
          )}
        </div>
        <dl className="grid grid-cols-1 gap-x-6 gap-y-1 text-sm sm:grid-cols-2 xl:grid-cols-4">
          {facts.map(([k, v]) => (
            <div key={k} className="flex min-w-0 gap-2">
              <dt className="shrink-0 text-muted-foreground">{k}</dt>
              <dd className="truncate tabular">{v}</dd>
            </div>
          ))}
        </dl>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span className="tabular">
            FG {ids.IDfg ?? "—"} · MLBAM {ids.mlbam_id ?? "—"} · BBRef {ids.bbref_id ?? "—"}
          </span>
          {links.map(([label, href]) => (
            <a
              key={label}
              href={href}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
            >
              {label}
              <ExternalLink className="size-3" />
            </a>
          ))}
        </div>
      </div>
    </div>
  )
}

const DEFAULT_CHART: Record<"bat" | "pit", string[]> = {
  bat: ["WAR", "wRC+", "OPS"],
  pit: ["WAR", "ERA", "FIP"],
}

function SeasonsPanel({ table, kind, totals }: { table: StatTable; kind: "bat" | "pit"; totals: StatRow | null }) {
  const [group, setGroup] = useState<ColumnGroup>("standard")
  const chartable = chartableColumns(table.columns)
  const [stat, setStat] = useState(
    () => DEFAULT_CHART[kind].find((k) => chartable.some((c) => c.key === k)) ?? chartable[0]?.key ?? "",
  )
  const statCol = chartable.find((c) => c.key === stat)
  const columns = useMemo(
    () => columnsFromMeta<StatRow>(pickColumns(table.columns, kind, group), { sticky: ["Season"] }),
    [table.columns, kind, group],
  )
  const series = table.rows.map((r) => ({
    Season: Number(r.Season),
    value: num(r[stat]),
    Team: typeof r.Team === "string" ? r.Team : undefined,
  }))

  return (
    <div className="space-y-4">
      {statCol && series.length > 1 && (
        <Card className="gap-2 px-4 py-4">
          <div className="space-y-2">
            <div className="text-sm font-medium">
              {statCol.label ?? statCol.key} <span className="font-normal text-muted-foreground">by season</span>
            </div>
            <StatPicker columns={chartable} value={stat} onChange={setStat} />
          </div>
          <SeasonLineChart data={series} label={statCol.label ?? statCol.key} format={normalizeFormat(statCol.format)} />
        </Card>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">Year by year</h2>
        <Segmented value={group} onChange={setGroup} options={columnGroups(kind)} />
      </div>
      <SeasonTable columns={columns} rows={table.rows} totals={totals} />
    </div>
  )
}

function StatPicker({
  columns,
  value,
  onChange,
}: {
  columns: ApiColumn[]
  value: string
  onChange: (v: string) => void
}) {
  return (
    <div role="group" aria-label="Chart stat" className="flex flex-wrap gap-1">
      {columns.map((c) => (
        <Button
          key={c.key}
          type="button"
          size="xs"
          variant={value === c.key ? "default" : "ghost"}
          aria-pressed={value === c.key}
          onClick={() => onChange(c.key)}
        >
          {c.label ?? c.key}
        </Button>
      ))}
    </div>
  )
}

function SimpleSection({ title, table }: { title: string; table: StatTable }) {
  const columns = useMemo(() => columnsFromMeta<StatRow>(table.columns, { sticky: ["Season"] }), [table.columns])
  return (
    <section className="space-y-2">
      <h2 className="text-sm font-semibold">{title}</h2>
      <SeasonTable columns={columns} rows={table.rows} />
    </section>
  )
}

function ProjectionsPanel({
  p,
  pitcher,
  system,
  setSystem,
  fetching,
}: {
  p: Profile
  pitcher: boolean
  system: string
  setSystem: (s: string) => void
  fetching: boolean
}) {
  const systems = useProjectionSystems()
  const bat = p.projections.bat
  const pit = p.projections.pit
  const none = (pitcher ? pit : bat).rows.length === 0
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-muted-foreground">System</span>
        <Select value={system} onValueChange={setSystem}>
          <SelectTrigger size="sm" className="w-44" aria-label="Projection system">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {(systems.data?.systems ?? [{ key: system, label: system, preseason_only: false }]).map((s) => (
              <SelectItem key={s.key} value={s.key}>
                {s.label}
                {s.preseason_only && <span className="text-xs text-muted-foreground">preseason</span>}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {fetching && <span className="text-xs text-muted-foreground">Loading…</span>}
      </div>
      {none ? (
        <EmptyState title="No projection" description={`${p.name} isn't projected by this system.`} />
      ) : (
        <>
          {!pitcher && bat.rows.length > 0 && <SimpleSection title="Batting projection" table={bat} />}
          {pitcher && pit.rows.length > 0 && <SimpleSection title="Pitching projection" table={pit} />}
        </>
      )}
    </div>
  )
}

function ProfileSkeleton() {
  return (
    <div aria-busy aria-label="Loading player">
      <Skeleton className="mb-4 h-4 w-16" />
      <div className="mb-6 flex gap-4">
        <Skeleton className="size-20 rounded-xl" />
        <div className="flex-1 space-y-2">
          <Skeleton className="h-7 w-64" />
          <Skeleton className="h-4 w-full max-w-lg" />
          <Skeleton className="h-4 w-80" />
        </div>
      </div>
      <Skeleton className="mb-6 h-72 w-full rounded-lg" />
      <Skeleton className="mb-3 h-8 w-72" />
      <Skeleton className="h-64 w-full rounded-xl" />
      <p className="mt-3 text-center text-xs text-muted-foreground">
        First visit to a player can take up to 20 seconds while Statcast seasons are fetched.
      </p>
    </div>
  )
}
