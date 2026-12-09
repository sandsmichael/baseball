export type GradeSource = "fangraphs" | "pipeline"
export type PipelineGrades = {
  mlbam_id?: number; overall_grade: number | null; grades: Record<string, number>
  overall_rank: number | null; org_rank: number | null; ETA: string | null
}
export const PIPELINE_TOOLS: Record<string, string> = {
  Hit: "Hit", Game: "Power", Spd: "Run", Fld: "Field", Arm: "Arm", FB: "Fastball", SL: "Slider",
  CB: "Curveball", CH: "Changeup", SPL: "Splitter", CT: "Cutter", SWP: "Sweeper", CMD: "Control",
}

/** No cross-provider fallback and no synthetic current grades. */
export function withGradeSource<T extends Record<string, unknown>>(row: T, source: GradeSource, pipeline?: PipelineGrades | null): T {
  if (source === "fangraphs") return row
  const grades: Record<string, unknown> = { FV: pipeline?.overall_grade ?? null, overall_rank: pipeline?.overall_rank ?? null,
    org_rank: pipeline?.org_rank ?? null, ETA: pipeline?.ETA ?? null, Risk: null }
  for (const key of [...Object.keys(PIPELINE_TOOLS), "Raw"]) {
    const value = pipeline?.grades[PIPELINE_TOOLS[key]] ?? null
    grades[key] = value
    grades[`${key}_current`] = null
    grades[`${key}_future`] = value
  }
  return { ...row, ...grades }
}
