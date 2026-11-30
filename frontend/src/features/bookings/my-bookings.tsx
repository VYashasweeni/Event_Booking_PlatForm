import { useQuery } from "@tanstack/react-query"
import { api } from "@/lib/api/client"
import type { ApiResponse } from "@/lib/api/client"
import { Card, CardHeader, CardTitle } from "@/components/ui/card"
import { useNavigate } from "react-router-dom"
import { useAuth } from "@/features/auth/auth-provider"

export interface BookingSummary {
  id: string
  eventId: string
  holdId: string
  userId: string
  quantity: number
  status: "CONFIRMED" | "CANCELLED"
  confirmedAt: string | null
  cancelledAt: string | null
  eventTitle: string
}

export const MyBookings = () => {
  const { userId } = useAuth()
  const navigate = useNavigate()

  const { data: bookings, isLoading, isError, error } = useQuery({
    queryKey: ["bookings", userId],
    queryFn: async () => {
      const response: AxiosResponse<ApiResponse<BookingSummary[]>> = await api().get("/api/me/bookings", {
        withCredentials: true,
      })
      if (response.data.success && response.data.data) {
        return response.data.data
      }
      throw new Error(response.data.detail || "Failed to fetch bookings")
    },
    enabled: !!userId,
  })

  if (!userId) {
    return (
      <div className="py-12">
        <p>Please log in to view your bookings</p>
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
        <p className="text-red-600">Error loading bookings</p>
        <Button onClick={() => window.location.reload()}>Retry</Button>
      </div>
    )
  }

  return (
    <div className="py-12">
      <h2 className="text-2xl font-bold mb-6">My Bookings</h2>

      {/* Upcoming bookings section */}
      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Upcoming Bookings</CardTitle>
        </CardHeader>
        <CardContent>
          {bookings
            .filter((b) => b.status === "CONFIRMED" && new Date(b.confirmedAt!) > new Date())
            .map((booking) => (
              <div key={booking.id} className="p-4 border-b last:border-0">
                <p className="font-medium">{booking.eventTitle}</p>
                <p className="text-sm text-muted-foreground">
                  Reference: {booking.id.substring(0, 8)}...
                </p>
                <p className="text-sm text-muted-foreground">
                  Quantity: {booking.quantity}
                </p>
                <p className="text-sm text-muted-foreground">
                  Booked: {new Date(booking.confirmedAt!).toLocaleDateString()}
                </p>
                <Button
                  asChild
                  size="sm"
                  variant="outline"
                  onClick={() => navigate(`/bookings/${booking.id}/cancel`)}
                >
                  Cancel
                </Button>
              </div>
            ))}
          {bookings.filter((b) => b.status === "CONFIRMED" && new Date(b.confirmedAt!) > new Date()).length === 0 && (
            <p className="text-center text-muted-foreground py-4">
              No upcoming bookings
            </p>
          )}
        </CardContent>
      </Card>

      {/* Past/cancelled bookings section */}
      <Card>
        <CardHeader>
          <CardTitle>Past Bookings</CardTitle>
        </CardHeader>
        <CardContent>
          {bookings
            .filter((b) => b.status === "CANCELLED" || new Date(b.cancelledAt!) < new Date())
            .map((booking) => (
              <div key={booking.id} className="p-4 border-b last:border-0">
                <p className="font-medium">{booking.eventTitle}</p>
                <p className="text-sm text-muted-foreground">
                  Reference: {booking.id.substring(0, 8)}...
                </p>
                <p className="text-sm text-muted-foreground">
                  Quantity: {booking.quantity}
                </p>
                <p className="text-sm text-muted-foreground">
                  Cancelled: {new Date(b.cancelledAt!).toLocaleDateString()}
                </p>
              </div>
            ))}
          {bookings.filter((b) => b.status === "CANCELLED" || new Date(b.cancelledAt!) < new Date()).length === 0 && (
            <p className="text-center text-muted-foreground py-4">
              No past bookings
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}