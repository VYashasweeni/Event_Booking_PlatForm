import { createContext, useContext, useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { getCurrentUserId } from "../lib/auth"

export const AuthContext = createContext<{
  userId: string | null
  isLoading: boolean
  login: (token: string) => void
  logout: () => void
  isAuthenticated: boolean
} | null>(null)

export const useAuth = () => {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error("useAuth must be used within AuthProvider")
  }
  return context
}

export const AuthProvider = ({ children }: { children: React.ReactNode }) => {
  const [userId, setUserId] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const navigate = useNavigate()

  useEffect(() => {
    const loadSession = async () => {
      try {
        const token = sessionStorage.getItem("seatflow-token")
        if (token) {
          const userId = await getCurrentUserId(token)
          if (userId) {
            setUserId(userId)
          } else {
            setUserId(null)
            sessionStorage.removeItem("seatflow-token")
          }
        }
      } catch (error) {
        console.error("Auth session load error", error)
        sessionStorage.removeItem("seatflow-token")
        setUserId(null)
      } finally {
        setIsLoading(false)
      }
    }

    loadSession()
  }, [navigate])

  const login = async (token: string) => {
    try {
      const validatedId = await getCurrentUserId(token)
      if (validatedId) {
        setUserId(validatedId)
        sessionStorage.setItem("seatflow-token", token)
      }
    } catch (error) {
      console.error("Auth login error", error)
    }
  }

  const logout = () => {
    setUserId(null)
    sessionStorage.removeItem("seatflow-token")
    navigate("/auth/login", { replace: true })
  }

  if (isLoading) {
    return null
  }

  return (
    <AuthContext.Provider value={{ userId, isLoading, login, logout, isAuthenticated: !!userId }}>
      {children}
    </AuthContext.Provider>
  )
}
