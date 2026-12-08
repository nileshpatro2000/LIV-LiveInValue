import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { getAccessToken, setAccessToken } from '../auth/tokenStore'
import type { ApiEnvelope, ApiErrorEnvelope, CsrfResponse, LoginResponse, PublicUser } from './types'

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/+$/, '')
const requestTimeout = 15_000
let csrfToken: string | null = null
let refreshInFlight: Promise<string | null> | null = null

export const httpClient = axios.create({
  baseURL: apiBaseUrl,
  timeout: requestTimeout,
})

httpClient.interceptors.request.use((config) => {
  const token = getAccessToken()
  if (token && !config.skipAuth) {
    config.headers.set('Authorization', `Bearer ${token}`)
  }
  return config
})

httpClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<ApiErrorEnvelope>) => {
    const config = error.config as InternalAxiosRequestConfig | undefined
    if (
      error.response?.status !== 401 ||
      !config ||
      config._retry ||
      config.skipAuthRefresh
    ) {
      return Promise.reject(error)
    }

    config._retry = true
    const token = await refreshAccessToken()
    if (!token) {
      setAccessToken(null)
      return Promise.reject(error)
    }

    config.headers.set('Authorization', `Bearer ${token}`)
    return httpClient.request(config)
  },
)

httpClient.interceptors.response.use((response) => {
  const token = response.headers['x-csrf-token']
  if (typeof token === 'string' && token) {
    csrfToken = token
  }
  return response
})

export async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) {
    return refreshInFlight
  }

  refreshInFlight = performRefresh()
  try {
    return await refreshInFlight
  } finally {
    refreshInFlight = null
  }
}

export async function logoutRequest(): Promise<void> {
  const token = await ensureCsrfToken()
  await httpClient.post(
    '/auth/logout',
    undefined,
    {
      withCredentials: true,
      skipAuthRefresh: true,
      headers: { 'X-CSRF-Token': token },
    },
  )
  csrfToken = null
}

async function performRefresh(): Promise<string | null> {
  const token = await ensureCsrfToken()
  try {
    const response = await axios.post<ApiEnvelope<LoginResponse>>(
      `${apiBaseUrl}/auth/refresh`,
      undefined,
      {
        timeout: requestTimeout,
        withCredentials: true,
        headers: { 'X-CSRF-Token': token },
      },
    )
    const rotatedCsrfToken = response.headers['x-csrf-token']
    if (typeof rotatedCsrfToken === 'string' && rotatedCsrfToken) {
      csrfToken = rotatedCsrfToken
    }
    const accessToken = response.data.data.access_token
    setAccessToken(accessToken)
    return accessToken
  } catch (error) {
    if (axios.isAxiosError<ApiErrorEnvelope>(error) && error.response?.status === 401) {
      return null
    }
    throw error
  }
}

async function ensureCsrfToken(): Promise<string> {
  if (csrfToken) {
    return csrfToken
  }

  const response = await axios.get<ApiEnvelope<CsrfResponse>>(`${apiBaseUrl}/auth/csrf`, {
    timeout: requestTimeout,
    withCredentials: true,
  })
  const headerToken = response.headers['x-csrf-token']
  const bodyToken = response.data.data.csrf_token
  const token = typeof headerToken === 'string' ? headerToken : bodyToken
  if (!token) {
    throw new Error('The Gateway did not return a CSRF token.')
  }
  csrfToken = token
  return token
}

export async function requestCurrentUser(): Promise<PublicUser> {
  const response = await httpClient.get<ApiEnvelope<PublicUser>>('/auth/me')
  return response.data.data
}

export function setCsrfTokenForSession(token: string | null): void {
  csrfToken = token
}
