import { useSearchParams } from "react-router"

/** Read/write one URL search param with a default (default values are removed from the URL). */
export function useParamState(key: string, fallback: string): [string, (v: string) => void] {
  const [params, setParams] = useSearchParams()
  const value = params.get(key) ?? fallback
  const set = (v: string) =>
    setParams(
      (p) => {
        if (v === fallback || v === "") p.delete(key)
        else p.set(key, v)
        return p
      },
      { replace: true },
    )
  return [value, set]
}
