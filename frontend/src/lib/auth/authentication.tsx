import { api } from "../client"
import type { AxiosResponse } from "axios"

export interface RegisterData {
  full_name: string
  email: string
  password: string
}

export interface LoginData {
  email: string
  password: string
}

export interface RegisterResponse {
  user: UserOut
  token: string
}

export interface LoginResponse {
  token: string
}

interface TokenOut {
  access_token: string
  token_type: string
}

interface UserOut {
  id: string
  full_name: string
  email: string
  role: string
  is_active: boolean
  created_at: string
}

export const register = async (data: RegisterData): Promise<RegisterResponse> => {
  const userResponse: AxiosResponse<UserOut> = await api().post("/api/auth/register", data)
  const tokenResponse: AxiosResponse<TokenOut> = await api().post("/api/auth/login", {
    email: data.email,
    password: data.password,
  })
  return { user: userResponse.data, token: tokenResponse.data.access_token }
}

export const login = async (data: LoginData): Promise<LoginResponse> => {
  const response: AxiosResponse<TokenOut> = await api().post("/api/auth/login", data)
  return { token: response.data.access_token }
}

export const getCurrentUserId = async (token: string): Promise<string | null> => {
  const response: AxiosResponse<UserOut> = await api().get("/api/auth/me", {
    headers: { Authorization: `Bearer ${token}` }
  })
  return response.data.id
}

export const logout = () => {
  sessionStorage.removeItem("seatflow-token")
}
