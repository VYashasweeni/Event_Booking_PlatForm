import { useQuery } from "@tanstack/react-query"
import { api } from "@/lib/api/client"
import type { ApiResponse } from "@/lib/api/client"
import { Card, CardHeader, CardTitle } from "@/components/ui/card"
import { useNavigate } from "react-router-dom"
import { useAuth } from "@/features/auth/auth-provider"

export interface HoldSummary {
  id: string
  eventId: string
  userId: string
  quantity: number
  status: "ACTIVE" | "CONFIRMED" | "CANCELLED" | "EXPIRED"
  expiresAt: string | null
  createdAt: string
  eventTitle: string
}

export const MyHolds = () => {
  const { userId } = useAuth()
  const navigate = useNavigate()

  const { data: holds, isLoading, isError, error } = useQuery({
    queryKey: ["holds", userId],
    queryFn: async () => {
      const response: AxiosResponse<ApiResponse<HoldSummary[]>> = await api().get("/api/me/holds", {
        withCredentials: true,
      })
      if (response.data.success && response.data.data) {
        return response.data.data
      }
      throw new Error(response.data.detail || "Failed to fetch holds")
    },
    enabled: !!userId,
  })

  if (!userId) {
    return (
      <div className="py-12">
        <p>Please log in to view your holds</p>
        <Button onClick={() => navigate("/auth/login")}>Login</Button>
      </div>
    )
  }

  if (isLoading) {
    return <div className="py-12">Loading...</div>
  }

  if (isError || error) {
    return (
      <div className="py-12 text-center">
        <p className="text-red-600">Error loading holds</p>
        <Button onClick={() => window.location.reload()}>Retry</Button>
      </div>
    )
  }

  return (
    <div className="py-12">
      <h2 className="text-2xl font-bold mb-6">My Active Holds</h2>

      {holds.map((hold) => (
        <Card key={hold.id} className="mb-4">
          <CardHeader>
            <CardTitle>
              {hold.eventTitle} - {hold.quantity} seat(s)
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-muted-foreground">
              Status: <span className="font-medium {hold.status === "ACTIVE" ? "text-primary-600" : hold.status === "CONFIRMED" ? "text-green-600" : hold.status === "CANCELLED" ? "text-gray-600" : "text-red-600"}">
                {hold.status}
              </span>
            </p>
            {hold.status === "ACTIVE" && hold.expiresAt && (
              <p className="text-sm text-muted-foreground">
                Expires: {new Date(hold.expiresAt).toLocaleString()}
              </p>
            )}
            <p className="text-sm text-muted-foreground">Booked: {hold.createdAt}</p>
            {hold.status === "ACTIVE" && (
              <Button
                asChild
                size="sm"
                onClick={() => navigate(`/holds/${hold.id}/confirm`)}
              >
                Confirm
              </Button>
            )}
            {hold.status === "ACTIVE" && (
              <Button
                asChild
                size="sm"
                variant="outline"
                onClick={() => navigate(`/holds/${hold.id}`)}
              >
                Cancel
              </Button>
            )}
          </CardContent>
        </Card>
      ))

      {holds.length === 0 && (
        <p className="text-center text-muted-foreground py-8">
          No active holds
        </p>
      )}
    </div>
  )
}