import { Link } from "react-router"
import { cn } from "@/lib/utils"

export const PRODUCT_NAME = "Baseball"

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={cn("size-7", className)}>
      <rect width="32" height="32" rx="7" className="fill-primary" />
      <path
        d="M16 6 26 16 16 26 6 16Z"
        fill="none"
        strokeWidth="2.4"
        strokeLinejoin="round"
        className="stroke-primary-foreground"
      />
      <circle cx="16" cy="16" r="2.4" className="fill-primary-foreground" />
    </svg>
  )
}

export function Logo({ className }: { className?: string }) {
  return (
    <Link to="/" className={cn("flex items-center gap-2 font-semibold tracking-tight", className)}>
      <LogoMark />
      <span className="text-[15px]">{PRODUCT_NAME}</span>
    </Link>
  )
}
