import { useQuery } from "@tanstack/react-query"
import { api } from "@/lib/api/client"
import type { ApiResponse } from "@/lib/api/client"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger } from "@/components/ui/select"
import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { Skeleton } from "@/components/ui/skeleton"

export interface EventSummary {
  id: string
  title: string
  organizer: string
  capacity: number
  available: number
  status: string
  createdAt: string
}

export interface EventsListProps {
  organizerId?: string
}

export const EventsList = ({ organizerId }: EventsListProps) => {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["events", organizerId],
    queryFn: async () => {
      const response: AxiosResponse<ApiResponse<EventSummary[]>> = await api().get("/api/events", {
        params: organizerId ? { organizerId } : undefined,
        withCredentials: true,
      })
      if (response.data.success && response.data.data) {
        return response.data.data
      }
      throw new Error(response.data.detail || "Failed to fetch events")
    },
    enabled: true,
  })

  const navigate = useNavigate()

  if (isLoading) {
    return (
      <div className="py-12">
        <Skeleton className="h-64 w-64 mx-auto mb-4" />
        <Skeleton className="h-6 w-3/4 mx-auto" />
        <Skeleton className="h-6 w-1/2 mx-auto" />
      </div>
    )
  }

  if (isError || error) {
    return (
      <div className="py-12 text-center">
        <p className="text-red-600">Error loading events</p>
        <Button onClick={() => window.location.reload()}>Retry</Button>
      </div>
    )
  }

  const events = data || []

  return (
    <div className="py-12">
      <h2 className="text-2xl font-bold mb-6">Events</h2>

      {/* Create Event button for organizers */}
      {organizerId ? (
        <Button
          asChild
          className="mb-4"
        >
          <a href="/organizer/create" className="hover:text-primary-600 transition-colors">
            Create Event
          </a>
        </Button>
      ) : (
        <Button
          asChild
          className="mb-4 hover:text-primary-600 transition-colors"
        >
          <a href="/auth/register" className="underline">Organiser? Create an account</a>
        </Button>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {events.map((event) => (
          <Card key={event.id} className="hover:shadow-md transition-shadow">
            <CardHeader>
              <CardTitle>{event.title}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-muted-foreground">
                <strong>Organizer:</strong> {event.organizer}
              </p>
              <p className="text-sm text-muted-foreground">
                <strong>Capacity:</strong> {event.capacity}
              </p>
              <p className="text-sm text-muted-foreground">
                <strong>Available:</strong> {event.available}
              </p>
              <p className="text-xs text-muted-foreground">
                {event.status}
              </p>
              <Button
                asChild
                className="mt-2 w-full"
              >
                <a
                  href `/events/${event.id}`
                  className="text-primary-600 hover underline"
                >
                  View
                </a>
              </Button>
            </CardContent>
          </Card>
        ))}
        {events.length === 0 && (
          <p className="col-span-full text-center text-muted-foreground py-8">
            No events found
          </p>
        )}
      </div>
    </div>
  )
}