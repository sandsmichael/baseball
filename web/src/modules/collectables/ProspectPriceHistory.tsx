import { QueryMethodology } from "./QueryUi"
import { money } from "./priceFormatting"
import { Fragment, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { api, errorText } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"

import type { ProspectQuery } from "./ProspectQueries"
import { priceBuckets, bucketPrice, type Pricing } from "./prospectPricing"

type Observation = Pricing & { season: number }

export function ProspectPriceHistory({ id, name, queryId = "top-prospects", hours = 24 }: { id: string; name: string; queryId?: ProspectQuery; hours?: number }) {
  const cosmic = queryId === "cosmic-war100"
  const [open, setOpen] = useState(false)
  const query = useQuery({
    queryKey: ["collectables", "price-history", id, queryId, hours],
    queryFn: ({ signal }) => api.get<{ rows: Observation[]; legacy_observations: number }>(`/collectables/${cosmic ? "cosmic-cards" : "prospect-cards"}/${encodeURIComponent(id)}/history`, cosmic ? undefined : { query_id: queryId, hours }, { signal }),
    enabled: open,
  })
  const rows = query.data?.rows ?? []
  const buckets = priceBuckets(cosmic, rows)
  const points = rows.map(row => ({ time: Date.parse(row.as_of), ...Object.fromEntries(buckets.map(({ value }) => [`bucket_${value}`, bucketPrice(row, value)?.median ?? null])) }))
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild><Button variant="outline" size="sm">Price history</Button></DialogTrigger>
    <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-3xl">
      <DialogHeader>
        <DialogTitle>{name} — {cosmic ? "serial" : "/499"} median history</DialogTitle>
        <DialogDescription className="sr-only">Saved median listing prices for this player and query.</DialogDescription>
      </DialogHeader>
      <QueryMethodology items={[
        cosmic ? "Cosmic medians group numbered print runs and combine grades." : "Bowman /499 autograph medians separate Raw, PSA 9 and PSA 10.",
        "Prices are saved USD asking prices/current bids, not completed-sale fair values. Shipping and tax are excluded; displayed dollars are rounded.",
        "Each successful scan saves an observation for this query. Empty scans create gaps, not zero prices. Results from older matching rules remain archived and are excluded.",
        `Showing ${rows.length} observations; ${query.data?.legacy_observations ?? 0} legacy observations excluded.`,
      ]} />
      {query.isPending ? <p role="status">Loading price history…</p> : query.isError ? <p role="alert">{errorText(query.error)} <Button variant="outline" onClick={() => void query.refetch()}>Retry</Button></p> : !rows.length ? <p>No observations yet. Run a scan to start collecting history.</p> : <>
        <div className="h-64 min-w-0" aria-label="Median price history chart">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={points} margin={{ top: 12, right: 20, bottom: 8, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="time" type="number" domain={['dataMin', 'dataMax']} tickFormatter={value => new Date(value).toLocaleDateString()} />
              <YAxis tickFormatter={value => money(Number(value))} width={65} />
              <Tooltip labelFormatter={value => new Date(Number(value)).toLocaleString()} formatter={(value, name) => [value == null ? "No priced listings" : money(Number(value)), name]} />
              <Legend />
              {buckets.map(({ value, label }, index) => <Line key={value} name={label} type="linear" dataKey={`bucket_${value}`} stroke={`var(--chart-${index % 5 + 1})`} strokeWidth={2} strokeDasharray={index >= 5 ? "5 3" : undefined} dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} />)}
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div className="max-h-56 overflow-auto rounded border">
          <table className="w-full text-left text-xs">
            <thead><tr className="border-b"><th className="p-2">Collected</th>{buckets.map(({ value, label }) => <Fragment key={value}><th className="p-2">{label} median</th><th className="p-2">{label} listings</th></Fragment>)}</tr></thead>
            <tbody>{[...rows].reverse().map(row => <tr key={`${row.season}-${row.as_of}`} className="border-b last:border-0"><td className="p-2">{new Date(row.as_of).toLocaleString()}</td>{buckets.map(({ value }) => {
              const price = bucketPrice(row, value)
              return <Fragment key={value}><td className="p-2">{price?.median == null ? "—" : money(price.median)}</td><td className="p-2">{price?.count ?? "—"}</td></Fragment>
            })}</tr>)}</tbody>
          </table>
        </div>
      </>}
    </DialogContent>
  </Dialog>
}
