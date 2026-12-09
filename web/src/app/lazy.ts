import type { ComponentType } from "react"

/** Route-level code splitting: `{ path: "x", lazy: page(() => import("./pages/X")) }` (page has a default export). */
export const page =
  (load: () => Promise<{ default: ComponentType }>) =>
  async () => ({ Component: (await load()).default })
