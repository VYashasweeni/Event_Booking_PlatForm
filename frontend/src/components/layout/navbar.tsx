import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { LogOut, User, Shield } from "lucide-react"
import { useAuth } from "@/features/auth/auth-provider"

export const Navbar = () => {
  const { userId, logout } = useAuth()
  const navigate = useNavigate()
  const [isMenuOpen, setIsMenuOpen] = useState(false)

  return (
    <header className="border-b bg-card border-border px-4 py-3">
      <div className="flex items-center justify-between max-w-7xl mx-auto">
        <div className="flex items-center gap-3">
          <span className="text-xl font-semibold">SeatFlow</span>
        </div>

        <nav className="hidden md:block items-center gap-8">
          <Link to="/events" className="hover:text-primary-600 transition-colors">
            Events
          </Link>

          {userId ? (
            <>
              <Link to="/my-bookings" className="hover:text-primary-600 transition-colors">
                My Bookings
              </Link>
              <Link to="/my-holds" className="hover:text-primary-600 transition-colors">
                My Holds
              </Link>
              <button
                onClick={() => {
                  setIsMenuOpen(true)
                }
                className="hover:text-red-600 transition-colors"
              >
                Log out
              </button>
            </>
          ) : (
            <>
              <Link to="/auth/login" className="hover:text-primary-600 transition-colors">
                Login
              </Link>
              <Link to="/auth/register" className="hover:text-primary-600 transition-colors">
                Register
              </Link>
            </>
          )}
        </nav>

        <button
          onClick={() => setIsMenuOpen(true)}
          className="md:hidden flex items-center gap-2 px-3 py-2 rounded-md hover:bg-border"
        >
          <span className="icon-text flex items-center">
            <span className="h-5 w-5">
              <User className="h-5 w-5 text-gray-700" />
            </span>
            <span className="ml-2 text-sm font-medium text-gray-700 hidden md:block">Menu</span>
          </span>
        </button>
      </div>

      {/* Mobile menu */}
      {isMenuOpen && (
        <div className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 flex items-center justify-center">
          <div className="bg-white w-full max-w-md rounded-lg shadow-xl space-y-6 px-8 py-8">
            <nav className="space-y-4">
              {userId ? (
                <>
                  <Link to="/my-bookings" className="hover:text-primary-600 transition-colors">
                    My Bookings
                  </Link>
                  <Link to="/my-holds" className="hover:text-primary-600 transition-colors">
                    My Holds
                  </Link>
                </>
              ) : (
                <>
                  <Link to="/auth/login" className="hover:text-primary-600 transition-colors">
                    Login
                  </Link>
                  <Link to="/auth/register" className="hover:text-primary-600 transition-colors">
                    Register
                  </Link>
                </>
              )}
            </nav>
            <button
              onClick={() => setIsMenuOpen(false)}
              className="w-full rounded-md bg-primary-600 py-3 text-center text-sm font-medium text-white hover:bg-primary-700"
            >
              Log out
            </button>
          </div>
        </div>
      )}
    </header>
  )
}