import { useEffect, useState } from 'react'
import { api, STATUS_LABELS } from './api'

// Les images passent par l'API (contrôle d'accès + déchiffrement SSE-C côté serveur) :
// elles sont récupérées avec le jeton puis affichées via une URL blob.
export function AuthImage({ path, alt, className, retry = false }) {
  const [src, setSrc] = useState(null)
  useEffect(() => {
    let url = null
    let cancelled = false
    let timer = null
    const load = async (attempt = 0) => {
      try {
        const res = await api(path, { raw: true })
        const blob = await res.blob()
        if (cancelled) return
        url = URL.createObjectURL(blob)
        setSrc(url)
      } catch (e) {
        // Miniature pas encore produite par le worker : on réessaie quelques fois
        if (retry && e.status === 404 && attempt < 10 && !cancelled) {
          timer = setTimeout(() => load(attempt + 1), 1500)
        }
      }
    }
    load()
    return () => {
      cancelled = true
      clearTimeout(timer)
      if (url) URL.revokeObjectURL(url)
    }
  }, [path, retry])
  if (!src) return <div className={`img-placeholder ${className || ''}`}>…</div>
  return <img src={src} alt={alt} className={className} />
}

export function StatusBadge({ status }) {
  return <span className={`badge badge-${status}`}>{STATUS_LABELS[status] || status}</span>
}

export function ErrorBox({ error }) {
  if (!error) return null
  return <div className="error">{error}</div>
}
