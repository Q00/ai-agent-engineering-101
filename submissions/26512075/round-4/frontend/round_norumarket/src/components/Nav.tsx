import { NavLink } from 'react-router-dom'
import 'glisse/styles.css'

interface NavItem {
  label: string
  to: string
  end?: boolean
}

interface NavProps {
  items?: NavItem[]
}

const defaultItems: NavItem[] = [
  { label: 'Home', to: '/', end: true },
  { label: 'About', to: '/dashboard', end: true },
]

export function Nav({ items = defaultItems }: NavProps) {
  return (
    <nav aria-label="Main" style={{ display: 'flex', gap: 8, padding: '.8rem 1rem', alignItems: 'center' }}>
      {items.map(({ label, to, end }) => (
        <NavLink key={to} to={to} end={end} style={{ textDecoration: 'none' }}>
          {({ isActive }) => (
            <span className="lg-glass lg-button" data-variant={isActive ? 'filled' : 'glass'}>
              {label}
            </span>
          )}
        </NavLink>
      ))}
    </nav>
  )
}
