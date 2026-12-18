const configuredBaseUrl = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/$/, '')
const rawBaseUrl = configuredBaseUrl || (import.meta.env.PROD ? '' : 'http://127.0.0.1:8001')
const baseUrl = rawBaseUrl.endsWith('/api') ? rawBaseUrl.slice(0, -4) : rawBaseUrl

export type ApiErrorKind = 'config' | 'cors_or_network' | 'http' | 'timeout' | 'invalid_response'

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly kind: ApiErrorKind,
    public readonly status?: number,
  ) {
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
  return `Backend merespons dengan status ${response.status}.`
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  if (!baseUrl) {
    throw new ApiError(
      'Konfigurasi API belum diatur. Set VITE_API_BASE_URL pada environment frontend.',
      'config',
    )
  }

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
    if (error instanceof TypeError) {
      throw new ApiError(
        'Permintaan ke backend gagal (kemungkinan CORS, jaringan, atau server tidak dapat dijangkau). Periksa origin CORS backend dan URL API.',
        'cors_or_network',
      )
    }
    throw new ApiError('Terjadi kesalahan jaringan saat menghubungi backend.', 'cors_or_network')
  }
  if (!response.ok) {
    throw new ApiError(await parseErrorMessage(response), 'http', response.status)
  }
  try {
    return (await response.json()) as T
  } catch {
    throw new ApiError('Respons backend bukan JSON yang valid.', 'invalid_response')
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
