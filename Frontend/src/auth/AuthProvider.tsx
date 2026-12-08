import { createContext, useCallback, useContext, useEffect, useMemo, useState, type PropsWithChildren } from 'react'
import { getCurrentProfile, loginUser, registerUser } from '../api/endpoints'
import { refreshAccessToken, logoutRequest } from '../api/httpClient'
import type { LoginRequest, PublicUser, RegisterRequest, RegisterResponse } from '../api/types'
import { getAccessToken, setAccessToken, subscribeToAccessToken } from './tokenStore'

interface AuthContextValue {
  user: PublicUser | null
  isInitializing: boolean
  bootstrapError: string | null
  login: (payload: LoginRequest) => Promise<PublicUser>
  register: (payload: RegisterRequest) => Promise<RegisterResponse>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)
let restoreSessionPromise: Promise<PublicUser | null> | null = null

function restoreSession(): Promise<PublicUser | null> {
  if (!restoreSessionPromise) {
    restoreSessionPromise = (async () => {
      const token = await refreshAccessToken()
      if (!token) {
        return null
      }
      return getCurrentProfile()
    })()
  }
  return restoreSessionPromise
}

export function AuthProvider({ children }: PropsWithChildren) {
  const [user, setUser] = useState<PublicUser | null>(null)
  const [isInitializing, setIsInitializing] = useState(true)
  const [bootstrapError, setBootstrapError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    const unsubscribe = subscribeToAccessToken((token) => {
      if (!token && active) {
        setUser(null)
      }
    })

    void restoreSession()
      .then((profile) => {
        if (active) {
          setUser(profile)
        }
      })
      .catch(() => {
        if (active) {
          setBootstrapError('We could not check for an existing session. You can still sign in below.')
        }
      })
      .finally(() => {
        if (active) {
          setIsInitializing(false)
        }
      })

    return () => {
      active = false
      unsubscribe()
    }
  }, [])

  const login = useCallback(async (payload: LoginRequest) => {
    setBootstrapError(null)
    const response = await loginUser(payload)
    setAccessToken(response.access_token)
    setUser(response.user)
    return response.user
  }, [])

  const register = useCallback(async (payload: RegisterRequest) => {
    setBootstrapError(null)
    const response = await registerUser(payload)
    if (response.access_token) {
      setAccessToken(response.access_token)
      setUser(response.user)
    } else {
      setAccessToken(null)
      setUser(null)
    }
    return response
  }, [])

  const logout = useCallback(async () => {
    try {
      await logoutRequest()
    } finally {
      setAccessToken(null)
      setUser(null)
      restoreSessionPromise = null
    }
  }, [])

  useEffect(() => {
    if (user && !getAccessToken()) {
      setUser(null)
    }
  }, [user])

  const value = useMemo(
    () => ({ user, isInitializing, bootstrapError, login, register, logout }),
    [user, isInitializing, bootstrapError, login, register, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext)
  if (!value) {
    throw new Error('useAuth must be used within AuthProvider.')
  }
  return value
}
