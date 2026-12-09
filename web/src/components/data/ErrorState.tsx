import { AlertCircle, RotateCw } from "lucide-react"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { errorText } from "@/lib/api"
import { cn } from "@/lib/utils"

interface ErrorStateProps {
  error: unknown
  title?: string
  /** Shows a Retry button, e.g. `() => query.refetch()`. */
  onRetry?: () => void
  className?: string
}

export function ErrorState({ error, title = "Something went wrong", onRetry, className }: ErrorStateProps) {
  return (
    <Alert variant="destructive" className={cn("items-start", className)}>
      <AlertCircle />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>
        <p>{errorText(error)}</p>
        {onRetry && (
          <Button variant="outline" size="sm" className="mt-2" onClick={onRetry}>
            <RotateCw />
            Retry
          </Button>
        )}
      </AlertDescription>
    </Alert>
  )
}
