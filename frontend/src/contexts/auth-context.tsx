import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { queryClient } from '@/lib/query-client'
import { clearAIRuntimeCapabilitySnapshot } from '@/lib/ai-runtime-capabilities'
import { getMeApi } from '@/services/auth'

export interface AuthUser {
  id: string
  email: string
  is_active: boolean
}

interface AuthContextValue {
  user: AuthUser | null
  token: string | null
  isLoading: boolean
  login: (token: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

const TOKEN_KEY = 'sw_token'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY))
  const [isLoading, setIsLoading] = useState(true)

  const logout = useCallback(() => {
    queryClient.clear()
    clearAIRuntimeCapabilitySnapshot()
    localStorage.removeItem(TOKEN_KEY)
    setToken(null)
    setUser(null)
  }, [])

  const login = useCallback(async (newToken: string) => {
    queryClient.clear()
    clearAIRuntimeCapabilitySnapshot()
    localStorage.setItem(TOKEN_KEY, newToken)
    setToken(newToken)
    const me = await getMeApi()
    setUser(me)
  }, [])

  useEffect(() => {
    function onAccountChange(event: StorageEvent) {
      if ((event.key === TOKEN_KEY || event.key === null) && localStorage.getItem(TOKEN_KEY) !== token) {
        queryClient.clear()
        window.location.reload()
      }
    }
    window.addEventListener('storage', onAccountChange)
    return () => window.removeEventListener('storage', onAccountChange)
  }, [token])

  useEffect(() => {
    if (!token) {
      setIsLoading(false)
      return
    }
    getMeApi()
      .then((me) => setUser(me))
      .catch(() => {
        localStorage.removeItem(TOKEN_KEY)
        setToken(null)
      })
      .finally(() => setIsLoading(false))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <AuthContext.Provider value={{ user, token, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
