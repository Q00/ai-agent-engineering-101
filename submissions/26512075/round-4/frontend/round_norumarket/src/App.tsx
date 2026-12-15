import { useLayoutEffect } from 'react'
import { useMatch } from 'react-router-dom'
import './App.css'
import { Nav } from './components/Nav'

function App() {
  const showDashboard = useMatch('/dashboard') !== null

  // The miniapp SDK owns these elements. Keep chat history and unsent text mounted.
  useLayoutEffect(() => {
    const chat = document.getElementById('scroll')
    const composer = document.querySelector<HTMLElement>('.app > footer')
    const dashboard = document.getElementById('dashboard-root')
    if (!chat || !composer || !dashboard) return

    chat.hidden = composer.hidden = showDashboard
    dashboard.hidden = !showDashboard
  }, [showDashboard])

  return <Nav />
}

export default App
