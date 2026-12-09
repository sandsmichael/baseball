import { Outlet } from "react-router"
import { PageHeader } from "@/components/layout/PageHeader"
import { RouteTabs, type RouteTab } from "@/components/layout/RouteTabs"

const TABS: RouteTab[] = [
  { label: "Batting", to: "batting" },
  { label: "Pitching", to: "pitching" },
]

export default function Leaderboards() {
  return (
    <>
      <PageHeader title="Leaderboards" description="Season stats, pitch arsenals and player projections.">
        <RouteTabs tabs={TABS} />
      </PageHeader>
      <Outlet />
    </>
  )
}
