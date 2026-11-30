import { useState, useEffect } from "react"
import { useNavigate, useLocation } from "react-router-dom"
import { api } from "@/lib/api/client"
import type { ApiResponse } from "@/lib/api/client"
import { Card, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { useAuth } from "@/features/auth/auth-provider"
import { HoldCountdown } from "@/components/holds/hold-countdown"

export interface BookingConfirmationData {
  id: string
  eventId: string
  holdId: string
  userId: string
  quantity: number
  status: "CONFIRMED"
  confirmedAt: string
  eventTitle: string
}

export const BookingConfirmationPage = () => {
  const { userId } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const { state } = location

  const [booking, setBooking] = useState<BookingConfirmationData | null>(null)
  const [countdownExpired, setCountdownExpired] = useState(false)
  const timerRef = useRef<NodeJS.Timeout | null>(null)

  // Get hold ID from state or location
  const holdId = state?.holdId || ""

  // Fetch booking if we have a hold ID in state
  useEffect(() => {
    if (holdId) {
      api().get(`/api/holds/${holdId}/confirm`, {
        withCredentials: true,
      })
        .then((response) => {
          if (response.data.success && response.data.data) {
            setBooking(response.data.data)
          }
        })
        .catch(() => {
          // If hold no longer valid, go back
          navigate("/my-holds", { replace: true })
        })
    }
  }, [holdId, navigate])

  // Start countdown from confirmedAt or create one
  useEffect(() => {
    if (booking && booking.confirmedAt) {
      const confirmedTime = new Date(booking.confirmedAt).getTime()
      const duration = 120 * 1000 // 2 minutes from confirmation

      const updateCountdown = () => {
        const now = new Date().getTime()
        const diff = confirmedTime + duration - now

        if (diff <= 0) {
          setCountdownExpired(true)
          if (timerRef.current) {
            clearTimeout(timerRef.current)
          }
        }
      }

      updateCountdown()
      timerRef.current = setInterval(updateCountdown, 1000)
    }
  }, [booking])

  if (!userId) {
    return (
      <div className="py-12">
        <p>Please log in to view your booking confirmation</p>
        <Button onClick={() => navigate("/auth/login")}>Login</Button>
      </div>
    )
  }

  if (countdownExpired) {
    return (
      <div className="py-12 text-center">
        <h3 className="text-xl font-bold mb-4">Booking Expired</h3>
        <p>Your booking has expired. Please make a new reservation.</p>
        <Button onClick={() => navigate("/my-holds")}>Go to My Holds</Button>
      </div>
    )
  }

  if (!booking) {
    return (
      <div className="py-20">
        <h2 className="text-2xl font-bold">Booking Confirmation</h2>
        <p>Loading your booking details...</p>
      </div>
    )
  }

  return (
    <div className="py-12">
      <nav className="mb-6">
        <Button asChild variant="outline" onClick={() => navigate("/my-bookings")}>
          ← Back to My Bookings
        </Button>
      </nav>

      <Card className="max-w-lg">
        <CardHeader>
          <CardTitle>Booking Confirmation</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 gap-4 mb-6">
            <div>
              <p className="text-sm text-muted-foreground">Event</p>
              <p className="font-medium">{booking?.eventTitle}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Reference</p>
              <p className="font-medium">{booking?.id}</p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 mb-6">
            <div>
              <p className="text-sm text-muted-foreground">Quantity</p>
              <p className="font-medium">{booking?.quantity}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Status</p>
              <p className="font-medium text-green-600">{booking?.status}</p>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 mb-6">
            <div>
              <p className="text-sm text-muted-foreground">Confirmed At</p>
              <p className="font-medium">{new Date(booking?.confirmedAt!).toLocaleString()}</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Expires</p>
              <p className="font-medium">
                {countdownExpired ? "Expired" : new Date(booking?.confirmedAt!.getTime() + 120 * 60 * 1000).toLocaleString()}
              </p>
            </div>
          </div>

          {countdownExpired || booking?.status === "CONFIRMED" && (
            <p className="text-sm text-muted-foreground">
              Your booking is secure. Please arrive early for the event.
            </p>
          )}

          {countdownExpired && (
            <p className="text-sm text-red-600">
              Your hold has expired and the seats have been released.
            </p>
          )}
        </CardContent>
      </Card>

      {!countdownExpired && (
        <HoldCountdown
          expiresAt={new Date(booking?.confirmedAt!.getTime() + 120 * 60 * 1000).toISOString()}
        />
      )}
    </div>
  )
}