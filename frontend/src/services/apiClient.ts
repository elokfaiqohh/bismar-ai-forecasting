const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8001').trim().replace(/\/$/, '')
const baseUrl = rawBaseUrl.endsWith('/api') ? rawBaseUrl.slice(0, -4) : rawBaseUrl

export class ApiError extends Error {
  constructor(message: string, public readonly status?: number) {
    super(message)
    this.name = 'ApiError'
  }
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as { detail?: unknown }
    if (typeof payload?.detail === 'string' && payload.detail.trim()) {
      return payload.detail
    }
  } catch {
    // Ignore non-JSON error bodies and fall back to status message.
  }
  return `Backend mengembalikan status ${response.status}.`
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init?.headers ?? {}),
      },
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('Backend tidak dapat dijangkau. Periksa koneksi API lalu coba lagi.')
  }
  if (!response.ok) {
    throw new ApiError(await parseErrorMessage(response), response.status)
  }
  try {
    return (await response.json()) as T
  } catch {
    throw new ApiError('Backend mengirim respons yang tidak dapat dibaca.')
  }
}

export function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return requestJson<T>(path, { method: 'GET', signal })
}

export function postJson<TResponse, TBody>(
  path: string,
  body: TBody,
  signal?: AbortSignal,
): Promise<TResponse> {
  return requestJson<TResponse>(path, {
    method: 'POST',
    signal,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export { baseUrl }
