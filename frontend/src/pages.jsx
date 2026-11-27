import { useCallback, useEffect, useState } from 'react'
import { api, ROLE_LABELS } from './api'
import { AuthImage, ErrorBox, StatusBadge } from './components'

const fmt = (d) => (d ? new Date(d).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) : '—')

function useLoader(loader) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const reload = useCallback(() => {
    loader().then(setData, (e) => setError(e.message))
  }, [loader])
  useEffect(() => {
    reload()
  }, [reload])
  return [data, error, reload, setError]
}

export function Login({ onLogin }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const submit = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      const { access_token } = await api('/auth/login', { method: 'POST', json: { email, password } })
      onLogin(access_token)
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <form className="card login" onSubmit={submit}>
      <h1>PCB Inspect</h1>
      <p className="muted">Contrôle visuel des composants électroniques</p>
      <label>
        E-mail
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
      </label>
      <label>
        Mot de passe
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
      </label>
      <ErrorBox error={error} />
      <button type="submit">Se connecter</button>
    </form>
  )
}

export function Lots({ user, onOpen }) {
  const loader = useCallback(() => api('/lots'), [])
  const [lots, error, reload, setError] = useLoader(loader)
  const [form, setForm] = useState({ order_number: '', board_reference: '', production_line: '' })
  const canCreate = user.role === 'operator' || user.role === 'admin'

  const create = async (e) => {
    e.preventDefault()
    try {
      await api('/lots', { method: 'POST', json: form })
      setForm({ order_number: '', board_reference: '', production_line: '' })
      reload()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section>
      <h2>Lots de production</h2>
      <ErrorBox error={error} />
      {canCreate && (
        <form className="card inline-form" onSubmit={create}>
          {[
            ['order_number', 'N° d’OF', 'OF-2026-0042'],
            ['board_reference', 'Référence carte', 'CTRL-MOTEUR-V3'],
            ['production_line', 'Ligne', 'CMS-1'],
          ].map(([k, label, ph]) => (
            <label key={k}>
              {label}
              <input value={form[k]} placeholder={ph} onChange={(e) => setForm({ ...form, [k]: e.target.value })} required />
            </label>
          ))}
          <button type="submit">Créer le lot</button>
        </form>
      )}
      <table>
        <thead>
          <tr>
            <th>OF</th><th>Carte</th><th>Ligne</th><th>Photos</th><th>En attente</th><th>OK</th><th>KO</th><th>Créé le</th>
          </tr>
        </thead>
        <tbody>
          {lots?.map((l) => (
            <tr key={l.id} className="clickable" onClick={() => onOpen(l.id)}>
              <td><b>{l.order_number}</b></td>
              <td>{l.board_reference}</td>
              <td>{l.production_line}</td>
              <td>{l.total}</td>
              <td>{l.pending}</td>
              <td className="ok">{l.ok}</td>
              <td className="ko">{l.ko}</td>
              <td>{fmt(l.created_at)}</td>
            </tr>
          ))}
          {lots?.length === 0 && (
            <tr><td colSpan="8" className="muted">Aucun lot pour l’instant.</td></tr>
          )}
        </tbody>
      </table>
    </section>
  )
}

export function LotDetail({ user, lotId, onBack }) {
  const loadLot = useCallback(() => api(`/lots/${lotId}`), [lotId])
  const loadInsp = useCallback(() => api(`/lots/${lotId}/inspections`), [lotId])
  const loadReports = useCallback(() => api(`/lots/${lotId}/reports`), [lotId])
  const [lot] = useLoader(loadLot)
  const [inspections, error, reloadInsp, setError] = useLoader(loadInsp)
  const [reports, , reloadReports] = useLoader(loadReports)
  const [componentRef, setComponentRef] = useState('')
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const canUpload = user.role === 'operator' || user.role === 'admin'

  // Rafraîchit la liste des rapports tant qu'un rapport est en cours de génération
  useEffect(() => {
    if (!reports?.some((r) => r.status === 'queued')) return
    const t = setTimeout(reloadReports, 2000)
    return () => clearTimeout(t)
  }, [reports, reloadReports])

  const upload = async (e) => {
    e.preventDefault()
    const form = new FormData()
    form.append('component_ref', componentRef)
    form.append('image', file)
    setBusy(true)
    try {
      await api(`/lots/${lotId}/inspections`, { method: 'POST', form })
      setComponentRef('')
      setFile(null)
      e.target.reset()
      reloadInsp()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const requestReport = async () => {
    await api(`/lots/${lotId}/reports`, { method: 'POST' })
    reloadReports()
  }

  const download = async (report) => {
    const res = await api(`/reports/${report.id}/file`, { raw: true })
    const url = URL.createObjectURL(await res.blob())
    const a = document.createElement('a')
    a.href = url
    a.download = `rapport-${lot?.order_number || lotId}.pdf`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <section>
      <button className="link" onClick={onBack}>← Retour aux lots</button>
      <h2>
        Lot {lot?.order_number} <span className="muted">· {lot?.board_reference} · ligne {lot?.production_line}</span>
      </h2>
      <ErrorBox error={error} />

      {canUpload && (
        <form className="card inline-form" onSubmit={upload}>
          <label>
            Repère composant
            <input value={componentRef} placeholder="U12" onChange={(e) => setComponentRef(e.target.value)} required />
          </label>
          <label>
            Photo (JPEG/PNG)
            <input type="file" accept="image/jpeg,image/png" onChange={(e) => setFile(e.target.files[0])} required />
          </label>
          <button type="submit" disabled={busy}>{busy ? 'Envoi…' : 'Envoyer pour validation'}</button>
        </form>
      )}

      <div className="grid">
        {inspections?.map((i) => (
          <figure key={i.id} className="card tile">
            <AuthImage path={`/inspections/${i.id}/thumbnail`} alt={i.component_ref} className="thumb" retry />
            <figcaption>
              <b>{i.component_ref}</b> <StatusBadge status={i.status} />
              {i.review_comment && <div className="comment">« {i.review_comment} »</div>}
            </figcaption>
          </figure>
        ))}
        {inspections?.length === 0 && <p className="muted">Aucune photo envoyée pour ce lot.</p>}
      </div>

      <h3>Rapports de contrôle</h3>
      <button onClick={requestReport}>Générer le rapport PDF</button>
      <ul className="reports">
        {reports?.map((r) => (
          <li key={r.id}>
            Rapport n°{r.id} — demandé le {fmt(r.created_at)} —{' '}
            {r.status === 'done' ? (
              <button className="link" onClick={() => download(r)}>Télécharger</button>
            ) : r.status === 'queued' ? (
              <i>génération en cours…</i>
            ) : (
              <span className="ko">échec</span>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

export function ReviewQueue() {
  const loader = useCallback(() => api('/inspections?status=pending'), [])
  const [queue, error, reload, setError] = useLoader(loader)
  const [comment, setComment] = useState('')
  const current = queue?.[0]

  const decide = async (decision) => {
    try {
      await api(`/inspections/${current.id}/review`, { method: 'POST', json: { decision, comment: comment || null } })
      setComment('')
      reload()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section>
      <h2>File de validation {queue && <span className="muted">({queue.length} en attente)</span>}</h2>
      <ErrorBox error={error} />
      {queue && !current && <p className="muted">Aucune photo en attente. Beau travail !</p>}
      {current && (
        <div className="card review">
          <AuthImage key={current.id} path={`/inspections/${current.id}/image`} alt={current.component_ref} className="full" />
          <div className="review-panel">
            <p>
              Composant <b>{current.component_ref}</b> — inspection n°{current.id}
              <br />
              <span className="muted">soumise le {fmt(current.submitted_at)}</span>
            </p>
            <label>
              Commentaire (obligatoire si KO)
              <textarea rows="4" value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Ex. : pont de soudure entre les broches 3 et 4" />
            </label>
            <div className="actions">
              <button className="btn-ok" onClick={() => decide('ok')}>✔ Conforme (OK)</button>
              <button className="btn-ko" onClick={() => decide('ko')}>✖ Non conforme (KO)</button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

export function Users() {
  const loader = useCallback(() => api('/users'), [])
  const [users, error, reload, setError] = useLoader(loader)
  const empty = { email: '', full_name: '', password: '', role: 'operator' }
  const [form, setForm] = useState(empty)
  const create = async (e) => {
    e.preventDefault()
    try {
      await api('/users', { method: 'POST', json: form })
      setForm(empty)
      reload()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <section>
      <h2>Comptes utilisateurs</h2>
      <ErrorBox error={error} />
      <form className="card inline-form" onSubmit={create}>
        <label>Nom<input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required /></label>
        <label>E-mail<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required /></label>
        <label>Mot de passe (12+)<input type="password" minLength="12" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required /></label>
        <label>
          Rôle
          <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
            {Object.entries(ROLE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <button type="submit">Créer</button>
      </form>
      <table>
        <thead><tr><th>Nom</th><th>E-mail</th><th>Rôle</th></tr></thead>
        <tbody>
          {users?.map((u) => (
            <tr key={u.id}><td>{u.full_name}</td><td>{u.email}</td><td>{ROLE_LABELS[u.role]}</td></tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
