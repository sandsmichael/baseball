import type { UseQueryResult } from "@tanstack/react-query"
import type { ReactNode } from "react"
import { ErrorState } from "@/components/data/ErrorState"
import { LoadingState } from "@/components/data/LoadingState"
import { cn } from "@/lib/utils"

/**
 * Renders loading / error (with retry) / data for a query. While refetching with
 * placeholder data the previous content is dimmed rather than replaced.
 */
export function Query<T>({
  query,
  loading = <LoadingState variant="table" />,
  errorTitle,
  children,
}: {
  query: UseQueryResult<T>
  loading?: ReactNode
  errorTitle?: string
  children: (data: T) => ReactNode
}) {
  if (query.isPending) return <>{loading}</>
  if (query.isError && !query.data)
    return <ErrorState error={query.error} title={errorTitle} onRetry={() => void query.refetch()} />
  if (query.data === undefined) return <>{loading}</>
  return (
    <div className={cn("transition-opacity", query.isPlaceholderData && query.isFetching && "pointer-events-none opacity-60")}>
      {query.isError && (
        <ErrorState error={query.error} title={errorTitle} onRetry={() => void query.refetch()} className="mb-3" />
      )}
      {children(query.data)}
    </div>
  )
}
