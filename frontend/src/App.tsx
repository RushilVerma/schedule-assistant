import { Navigate, NavLink, Outlet, Route, Routes } from 'react-router-dom'
import AssistantPage from './features/chat/AssistantPage'
import SchedulePage from './features/schedule/SchedulePage'
import SettingsPage from './features/settings/SettingsPage'

// Pages appear here only once they work.
const NAV = [
  { to: '/', label: 'Chat' },
  { to: '/schedule', label: 'Schedule' },
  { to: '/settings', label: 'Settings' },
]

export default function App() {
  return (
    <div className="min-h-screen md:flex">
      <nav className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line bg-surface p-4 md:sticky md:top-0 md:h-screen md:w-44 md:shrink-0 md:flex-col md:flex-nowrap md:items-stretch md:border-r md:border-b-0">
        <p className="text-lg font-semibold md:mb-2 md:px-3">DayFlow</p>
        <ul className="flex flex-wrap gap-1 md:flex-col">
          {NAV.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.to === '/'}
                className={({ isActive }) =>
                  `block rounded-md px-3 py-2 text-sm ${isActive ? 'bg-raised font-medium' : 'text-muted hover:text-ink'}`
                }
              >
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <main className="w-full min-w-0">
        <Routes>
          {/* The chat is the home screen and fills the window; it includes the dashboard. */}
          <Route path="/" element={<AssistantPage />} />
          <Route element={<Page />}>
            <Route path="/schedule" element={<SchedulePage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  )
}

function Page() {
  return (
    <div className="mx-auto w-full max-w-5xl p-4 md:p-8">
      <Outlet />
    </div>
  )
}
