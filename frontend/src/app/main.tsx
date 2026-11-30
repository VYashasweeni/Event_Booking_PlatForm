import React from "react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { RouterProvider, useRoutes } from "react-router-dom"
import { routes } from "./routes"
import { AuthProvider } from "./features/auth/auth-provider"
import { dashboardRoutes } from "./routes/dashboard-routes"

const queryClient = new QueryClient({
  defaultStaleTime: 1000 * 60,
  defaultCacheTime: 1000 * 60 * 5,
  refetchOnWindowFocus: true,
})

function Root() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <RouterProvider routes={routes} />
      </AuthProvider>
    </QueryClientProvider>
  )
}

ReactDOM.createRoot(document.getElementById("root")!).render(<Root />)