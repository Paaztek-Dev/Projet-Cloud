// Client HTTP minimal de l'API. Le jeton JWT est conservé en sessionStorage
// (effacé à la fermeture de l'onglet) et envoyé dans l'en-tête Authorization.

const TOKEN_KEY = 'pcb.token'

export const getToken = () => sessionStorage.getItem(TOKEN_KEY)
export const setToken = (t) => (t ? sessionStorage.setItem(TOKEN_KEY, t) : sessionStorage.removeItem(TOKEN_KEY))

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

export async function api(path, { method = 'GET', json, form, raw = false } = {}) {
  const headers = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  let body
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(json)
  } else if (form) {
    body = form
  }
  const res = await fetch(`/api${path}`, { method, headers, body })
  if (res.status === 401 && token) {
    setToken(null)
    window.dispatchEvent(new Event('pcb:logout'))
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      const data = await res.json()
      detail = typeof data.detail === 'string' ? data.detail : 'Requête invalide'
    } catch {
      /* réponse non JSON */
    }
    throw new ApiError(res.status, detail)
  }
  if (raw) return res
  return res.status === 204 ? null : res.json()
}

export const ROLE_LABELS = { operator: 'Opérateur', expert: 'Expert qualité', admin: 'Administrateur' }
export const STATUS_LABELS = { pending: 'En attente', ok: 'OK', ko: 'KO' }
