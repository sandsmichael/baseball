import { Navigate, useLocation } from "react-router"

export default function WatchlistRedirect() {
  const location = useLocation()
  return <Navigate replace to={location.pathname.replace("/research/prospects/watchlist", "/collectables/watchlist") + location.search} />
}
