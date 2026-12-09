import { isRouteErrorResponse, Link, useRouteError } from "react-router"
import { ErrorState } from "@/components/data/ErrorState"
import { Button } from "@/components/ui/button"

/** Router-level error boundary (render errors, failed lazy chunks). */
export default function RouteError() {
  const error = useRouteError()
  const err = isRouteErrorResponse(error) ? new Error(`${error.status} ${error.statusText}`) : error
  return (
    <div className="mx-auto flex max-w-xl flex-col gap-4 px-6 py-24">
      <ErrorState error={err} title="This page failed to load" onRetry={() => window.location.reload()} />
      <Button asChild variant="ghost" className="self-start">
        <Link to="/">Back home</Link>
      </Button>
    </div>
  )
}
