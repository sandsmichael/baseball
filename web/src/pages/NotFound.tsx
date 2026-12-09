import { ArrowLeft, Compass } from "lucide-react"
import { Link } from "react-router"
import { Button } from "@/components/ui/button"

export default function NotFound() {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-4 px-6 py-24 text-center">
      <div className="flex size-12 items-center justify-center rounded-full bg-muted">
        <Compass className="size-6 text-muted-foreground" />
      </div>
      <div className="space-y-1">
        <p className="text-sm font-medium text-muted-foreground">404</p>
        <h1 className="text-2xl font-semibold tracking-tight">Page not found</h1>
        <p className="text-sm text-muted-foreground">That page doesn’t exist or has moved.</p>
      </div>
      <Button asChild variant="outline">
        <Link to="/">
          <ArrowLeft />
          Back home
        </Link>
      </Button>
    </div>
  )
}
