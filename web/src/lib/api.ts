/** Typed fetch wrapper for the FastAPI backend. All paths are relative to `/api`. */

export const API_BASE = `${import.meta.env.BASE_URL}api`

export class ApiError extends Error {
  readonly status: number
  readonly body: unknown

  constructor(status: number, message: string, body?: unknown) {
    super(message)
    this.name = "ApiError"
    this.status = status
    this.body = body
  }
}

export type QueryParams = Record<
  string,
  string | number | boolean | null | undefined | Array<string | number>
>

function buildUrl(path: string, params?: QueryParams): string {
  const url = `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`
  if (!params) return url
  const qs = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined) continue
    if (Array.isArray(value)) value.forEach((v) => qs.append(key, String(v)))
    else qs.set(key, String(value))
  }
  const q = qs.toString()
  return q ? `${url}?${q}` : url
}

async function parseBody(res: Response): Promise<unknown> {
  const text = await res.text()
  if (!text) return undefined
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

function errorMessage(res: Response, body: unknown): string {
  if (body && typeof body === "object") {
    const { error, message } = body as { error?: unknown; message?: unknown }
    if (typeof error === "string") return error
    if (typeof message === "string") return message
  }
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail
    if (typeof detail === "string") return detail
    return JSON.stringify(detail)
  }
  if (typeof body === "string" && body.length < 300) return body
  return `${res.status} ${res.statusText}`
}

export type RequestOptions = Omit<RequestInit, "body"> & {
  params?: QueryParams
  /** Serialized as JSON. */
  body?: unknown
}

type MethodOptions = Omit<RequestOptions, "method" | "body">

export async function request<T>(
  path: string,
  { params, body, headers, ...init }: RequestOptions = {},
): Promise<T> {
  let res: Response
  try {
    res = await fetch(buildUrl(path, params), {
      ...init,
      headers: {
        Accept: "application/json",
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...headers,
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch (err) {
    throw new ApiError(0, "Network error — is the API running?", err)
  }
  const data = await parseBody(res)
  if (!res.ok) throw new ApiError(res.status, errorMessage(res, data), data)
  return data as T
}

export const api = {
  get: <T>(path: string, params?: QueryParams, init?: MethodOptions) =>
    request<T>(path, { ...init, method: "GET", params: { ...init?.params, ...params } }),
  post: <T>(path: string, body?: unknown, init?: MethodOptions) =>
    request<T>(path, { ...init, method: "POST", body }),
  put: <T>(path: string, body?: unknown, init?: MethodOptions) =>
    request<T>(path, { ...init, method: "PUT", body }),
  delete: <T>(path: string, init?: MethodOptions) => request<T>(path, { ...init, method: "DELETE" }),
}

/** Convenience aliases. */
export const get = api.get
export const post = api.post

/** Human-readable message for any thrown value (ApiError includes the HTTP status). */
export function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.status ? `${error.message} (HTTP ${error.status})` : error.message
  if (error instanceof Error) return error.message
  return String(error)
}
