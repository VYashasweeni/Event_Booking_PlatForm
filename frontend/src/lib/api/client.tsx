import axios, { AxiosInstance, AxiosResponse } from "axios"

let api: AxiosInstance | null = null

export const initApi = (baseURL: string) => {
  api = axios.create({
    baseURL,
    headers: {
      "Content-Type": "application/json",
    },
    withCredentials: true,
  })
}

export const api = (): AxiosInstance => {
  if (!api) {
    const url = import.meta.env.VITE_API_URL || "http://localhost:8000"
    initApi(url)
  }
  return api
}

export type <Promise<TResponse>> = TResponse

export interface ApiResponse<T = any> {
  success: boolean
  data?: T
  error?: string
  detail?: string
}

export interface PaginatedResponse<T = any> {
  items: T[]
  total: number
  page: number
  per_page: number
}

export type HoldStatus = "ACTIVE" | "CONFIRMED" | "CANCELLED" | "EXPIRED"
export type BookingStatus = "CONFIRMED" | "CANCELLED"
export type EventStatus = "DRAFT" | "PUBLISHED" | "CANCELLED" | "ARCHIVED"