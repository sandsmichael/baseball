import { PageHeader } from "@/components/layout/PageHeader"
import { ProjectionLeaderboard } from "../components/ProjectionLeaderboard"
import { Field, FilterBar, Segmented } from "@/modules/research/components/controls"
import { useParam } from "@/modules/research/lib"

export default function Projections() {
  const [kind, setKind] = useParam("kind", "bat")
  return <>
    <PageHeader title="Projections" description="Compare projected and actual player stats with H2H, Roto and points values." />
    <FilterBar><Field label="Players"><Segmented value={kind === "pit" ? "pit" : "bat"} onChange={setKind}
      options={[{ value: "bat", label: "Batters" }, { value: "pit", label: "Pitchers" }]} /></Field></FilterBar>
    <ProjectionLeaderboard kind={kind === "pit" ? "pit" : "bat"} />
  </>
}
