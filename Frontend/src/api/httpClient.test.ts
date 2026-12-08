import axios, { type AxiosAdapter } from 'axios'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setAccessToken } from '../auth/tokenStore'
import { httpClient, logoutRequest, refreshAccessToken, setCsrfTokenForSession } from './httpClient'

describe('CSRF token rotation', () => {
  let observedLogoutToken: string | undefined
  let loginCsrfToken: string | null

  beforeEach(() => {
    observedLogoutToken = undefined
    loginCsrfToken = null
    setCsrfTokenForSession('csrf-before-auth')
    httpClient.defaults.adapter = (async (config) => {
      if (config.url === '/auth/logout') {
        const csrfHeader = config.headers.get('X-CSRF-Token')
        observedLogoutToken = typeof csrfHeader === 'string' ? csrfHeader : undefined
      }
      return {
        data: { data: { access_token: 'fresh-access' } },
        status: 200,
        statusText: 'OK',
        headers: config.url === '/auth/login' && loginCsrfToken
          ? { 'x-csrf-token': loginCsrfToken }
          : {},
        config,
      }
    }) as AxiosAdapter
  })

  afterEach(() => {
    setCsrfTokenForSession(null)
    setAccessToken(null)
    vi.restoreAllMocks()
  })

  it('uses the rotated token returned after login for logout', async () => {
    loginCsrfToken = 'csrf-after-login'

    await httpClient.post('/auth/login', {})
    await logoutRequest()

    expect(observedLogoutToken).toBe('csrf-after-login')
  })

  it('uses the rotated token returned after refresh for logout', async () => {
    vi.spyOn(axios, 'post').mockResolvedValue({
      data: { data: { access_token: 'fresh-access' } },
      status: 200,
      statusText: 'OK',
      headers: { 'x-csrf-token': 'csrf-after-refresh' },
      config: {},
    })

    await refreshAccessToken()
    await logoutRequest()

    expect(observedLogoutToken).toBe('csrf-after-refresh')
  })
})
