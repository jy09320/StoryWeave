import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { endSession } from '@/lib/api-client'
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
  signedOut: boolean
  login: (token: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

const TOKEN_KEY = 'sw_token'

function clearPrivateSession() {
  endSession()
  void queryClient.cancelQueries()
  queryClient.clear()
  clearAIRuntimeCapabilitySnapshot()
  for (const key of ['storyweave-editor-ai-panel-snapshots', 'storyweave.editor-ai-draft',
    'storyweave.editor-ai-preview', 'storyweave.editor-route-context', 'storyweave.editor-utility-context',
    'storyweave.toolbox-input-draft', 'storyweave.toolbox-result-draft']) sessionStorage.removeItem(key)
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [signedOut, setSignedOut] = useState(false)
  const [user, setUser] = useState<AuthUser | null>(null)
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY))
  const [isLoading, setIsLoading] = useState(true)

  const logout = useCallback(() => {
    setSignedOut(true)
    clearPrivateSession()
    localStorage.removeItem(TOKEN_KEY)
    setToken(null)
    setUser(null)
  }, [])

  const login = useCallback(async (newToken: string) => {
    clearPrivateSession()
    localStorage.setItem(TOKEN_KEY, newToken)
    setToken(newToken)
    const me = await getMeApi()
    if (localStorage.getItem(TOKEN_KEY) !== newToken) throw new Error('登录状态已改变，请重新登录。')
    setSignedOut(false)
    setUser(me)
  }, [])

  useEffect(() => {
    function onAccountChange(event: StorageEvent) {
      if ((event.key === TOKEN_KEY || event.key === null) && localStorage.getItem(TOKEN_KEY) !== token) {
        clearPrivateSession()
        window.location.reload()
      }
    }
    function restore(event: PageTransitionEvent) {
      if (event.persisted && localStorage.getItem(TOKEN_KEY) !== token) {
        clearPrivateSession()
        window.location.reload()
      }
    }
    window.addEventListener('pageshow', restore)
    window.addEventListener('storage', onAccountChange)
    return () => {
      window.removeEventListener('pageshow', restore)
      window.removeEventListener('storage', onAccountChange)
    }
  }, [token])

  useEffect(() => {
    if (!token) {
      setIsLoading(false)
      return
    }
    let active = true
    getMeApi()
      .then(me => { if (active && localStorage.getItem(TOKEN_KEY) === token) setUser(me) })
      .catch(() => {
        if (!active || localStorage.getItem(TOKEN_KEY) !== token) return
        clearPrivateSession()
        localStorage.removeItem(TOKEN_KEY)
        setToken(null)
      })
      .finally(() => { if (active) setIsLoading(false) })
    return () => { active = false }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <AuthContext.Provider value={{ user, token, isLoading, signedOut, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
