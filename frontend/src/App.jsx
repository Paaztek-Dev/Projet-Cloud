import { useEffect, useState } from 'react'
import { api, getToken, ROLE_LABELS, setToken } from './api'
import { Login, LotDetail, Lots, ReviewQueue, Users } from './pages'

export default function App() {
  const [user, setUser] = useState(null)
  const [ready, setReady] = useState(!getToken())
  const [view, setView] = useState({ name: 'lots' })

  const loadMe = () =>
    api('/auth/me')
      .then((u) => {
        setUser(u)
        setView({ name: u.role === 'expert' ? 'review' : 'lots' })
      })
      .catch(() => setToken(null))
      .finally(() => setReady(true))

  useEffect(() => {
    if (getToken()) loadMe()
    const onLogout = () => setUser(null)
    window.addEventListener('pcb:logout', onLogout)
    return () => window.removeEventListener('pcb:logout', onLogout)
  }, [])

  if (!ready) return null
  if (!user) {
    return (
      <main className="center">
        <Login
          onLogin={(token) => {
            setToken(token)
            loadMe()
          }}
        />
      </main>
    )
  }

  const tabs = [
    ['lots', 'Lots'],
    ...(user.role === 'expert' ? [['review', 'Validation']] : []),
    ...(user.role === 'admin' ? [['users', 'Comptes']] : []),
  ]

  return (
    <>
      <header>
        <span className="brand">▣ PCB Inspect</span>
        <nav>
          {tabs.map(([k, label]) => (
            <button key={k} className={view.name === k ? 'tab active' : 'tab'} onClick={() => setView({ name: k })}>
              {label}
            </button>
          ))}
        </nav>
        <span className="who">
          {user.full_name} · {ROLE_LABELS[user.role]}
          <button
            className="link"
            onClick={() => {
              setToken(null)
              setUser(null)
            }}
          >
            Déconnexion
          </button>
        </span>
      </header>
      <main>
        {view.name === 'lots' && <Lots user={user} onOpen={(id) => setView({ name: 'lot', id })} />}
        {view.name === 'lot' && <LotDetail user={user} lotId={view.id} onBack={() => setView({ name: 'lots' })} />}
        {view.name === 'review' && <ReviewQueue />}
        {view.name === 'users' && <Users />}
      </main>
    </>
  )
}
