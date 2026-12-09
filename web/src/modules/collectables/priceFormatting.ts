/** Display whole currency units without changing stored prices or sort values. */
export function money(value: number | null | undefined, currency = "USD") {
  return value == null ? "—" : new Intl.NumberFormat("en-US", {
    style: "currency", currency, minimumFractionDigits: 0, maximumFractionDigits: 0,
  }).format(value)
}
