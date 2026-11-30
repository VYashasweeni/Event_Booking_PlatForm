import { useQuery } from "@tanstack/react-query"
import { api } from "@/lib/api/client"
import type { ApiResponse } from "@/lib/api/client"
import { Card, CardHeader, CardTitle } from "@/components/ui/card"
import { useNavigate, useAuth } from "@/features/auth/auth-provider"

export const ProfilePage = () => {
  const { userId } = useAuth()
  const navigate = useNavigate()

  if (!userId) {
    return (
      <div className="py-12">
        <p>Please log in to view your profile</p>
        <Button onClick={() => navigate("/auth/login")}>Login</Button>
      </div>
    )
  }

  const { data: user, isLoading, isError, error } = useQuery({
    queryKey: ["user", userId],
    queryFn: async () => {
      const response: AxiosResponse<ApiResponse<{ id: string; email: string; role: string }>> = await api().get("/api/auth/me", {
        withCredentials: true,
      })
      if (response.data.success && response.data.data) {
        return response.data.data
      }
      throw new Error(response.data.detail || "Failed to fetch profile")
    },
  })

  if (isLoading) {
    return <div className="py-12">Loading profile...</div>
  }

  if (isError || error) {
    return (
      <div className="py-12 text-center">
        <p className="text-red-600">Error loading profile</p>
        <Button onClick={() => window.location.reload()}>Retry</Button>
      </div>
    )
  }

  return (
    <div className="py-12">
      <h2 className="text-2xl font-bold mb-6">Profile</h2>

      <Card>
        <CardHeader>
          <CardTitle>Account Information</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">
            <strong>Email:</strong> {user.email}
          </p>
          <p className="text-sm text-muted-foreground">
            <strong>Role:</strong> {user.role}
          </p>
          <p className="text-sm text-muted-foreground">
            <strong>User ID:</strong> {user.id}
          </p>
        </CardContent>
      </Card>
    </div>
  )
}