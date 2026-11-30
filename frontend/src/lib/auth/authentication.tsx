import { api } from "../client"
import type { ApiResponse } from "../client"

export interface RegisterData {
  email: string
  password: string
  role?: "USER" | "ORGANIZER"
}

export interface LoginData {
  email: string
  password: string
}

export interface RegisterResponse {
  user: {
    id: string
    email: string
    role: string
  }
  token: string
}

export interface LoginResponse {
  token: string
  user: {
    id: string
    email: string
    role: string
  }
}

export const register = async (data: RegisterData): Promise<RegisterResponse> => {
  const response: AxiosResponse<ApiResponse<RegisterResponse>> = await api().post("/api/auth/register", data)
  if (response.data.success && response.data.data) {
    return response.data.data
  }
  throw new Error(response.data.detail || "Registration failed")
}

export const login = async (data: LoginData): Promise<LoginResponse> => {
  const response: AxiosResponse<ApiResponse<LoginResponse>> = await api().post("/api/auth/login", data)
  if (response.data.success && response.data.data) {
    return response.data.data
  }
  throw new Error(response.data.detail || "Login failed")
}

export const getCurrentUserId = async (token: string): Promise<string | null> => {
  const response: AxiosResponse = await api().post("/api/auth/me", {}, {
    headers: { Authorization: `Bearer ${token}` }
  })
  if (response.status === 200 && response.data.success && response.data.data) {
    return response.data.data.user.id
  }
  return null
}

export const logout = async () => {
  await api().post("/api/auth/login", {}, {
    headers: { Authorization: "Bearer " + sessionStorage.getItem("seatflow-token") }
  })
  sessionStorage.removeItem("seatflow-token")
}
