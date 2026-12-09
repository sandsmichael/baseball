import { Link } from "react-router"

export function playerProfileHref(id: string, prospect = false, season?: number) {
  return prospect
    ? `/research/prospects/players/${encodeURIComponent(id)}${season ? `?season=${season}` : ""}`
    : `/research/players/${encodeURIComponent(id)}`
}

export function PlayerProfileLink({ href, name }: { href: string; name: string }) {
  return <Link to={href} target="_blank" rel="noopener noreferrer" title={`${name} — open Baseball player profile in a new tab`}
    onClick={event => event.stopPropagation()} onAuxClick={event => event.stopPropagation()}
    className="block truncate font-medium text-primary hover:underline focus-visible:outline-2 focus-visible:outline-primary">{name}</Link>
}
