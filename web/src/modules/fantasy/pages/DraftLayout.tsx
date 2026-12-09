import { PageHeader } from "@/components/layout/PageHeader"
import { ProjectionLeaderboard } from "../components/ProjectionLeaderboard"
import { Field, FilterBar, Segmented } from "@/modules/research/components/controls"
import { useParam } from "@/modules/research/lib"

export default function DraftLayout() {
  const [kind, setKind] = useParam("kind", "bat")
  return <>
    <PageHeader title="Draft" description="Shared leaderboard values with your own saved player order." />
    <FilterBar><Field label="Players"><Segmented value={kind === "pit" ? "pit" : "bat"} onChange={setKind}
      options={[{ value: "bat", label: "Batters" }, { value: "pit", label: "Pitchers" }]} /></Field></FilterBar>
    <ProjectionLeaderboard kind={kind === "pit" ? "pit" : "bat"} draft />
  </>
}
