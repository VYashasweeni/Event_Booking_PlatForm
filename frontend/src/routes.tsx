import { Routes, Route } from "react-router-dom"
import { publicRoutes } from "./features/auth/routes"
import { protectedRoutes } from "./features/protected-routes"
import { Outlet, Navigate } from "react-router-dom"

export const routes = () => (
  <Routes>
    {publicRoutes()}
    {protectedRoutes()}
  </Routes>
)

export const protectedRoutes = () => {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <Navigate to="/events" replace />
        }
      />
      <Route path="/events" element={<EventsList />} />
      <Route path="/events/:eventId" element={<EventDetail />} />
      <Route path="/my-bookings" element={<MyBookings />} />
      <Route path="/my-holds" element={<MyHolds />} />
      <Route path="/profile" element={<Profile />} />
      <Route path="/organizer/create" element={<OrganizerCreate />} />
      <Route path="/404" element={<NotFound />} />
      <Route path="*" element={<Navigate to="/404" replace />} />
    </Routes>
  )
}

export const publicRoutes = () => {
  return (
    <Routes>
      <Route path="/auth/register" element={<RegisterPage />} />
      <Route path="/auth/login" element={<LoginPage />} />
      <Route path="/" element={<Navigate to="/events" replace />} />
    </Routes>
  )
}