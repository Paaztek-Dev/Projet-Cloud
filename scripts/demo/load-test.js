// Test de charge k6 : montée progressive pour déclencher l'autoscaling (HPA) du back-end.
// Lancement : scripts/demo/hpa-demo.sh  (k6 tourne dans un conteneur Docker)
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = __ENV.BASE_URL || 'https://pcb.localhost';

export const options = {
  insecureSkipTLSVerify: true, // CA locale auto-signée
  scenarios: {
    montee: {
      executor: 'ramping-vus',
      stages: [
        { duration: '1m', target: 20 },
        { duration: '3m', target: 60 },
        { duration: '2m', target: 60 },
        { duration: '1m', target: 0 },
      ],
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],            // SLO disponibilité (marge large)
    'http_req_duration{kind:read}': ['p(95)<500'],
  },
};

export function setup() {
  const res = http.post(`${BASE}/api/auth/login`,
    JSON.stringify({ email: __ENV.EMAIL, password: __ENV.PASSWORD }),
    { headers: { 'Content-Type': 'application/json' } });
  check(res, { 'connexion OK': (r) => r.status === 200 });
  return { token: res.json('access_token') };
}

export default function (data) {
  const params = { headers: { Authorization: `Bearer ${data.token}` }, tags: { kind: 'read' } };
  const lots = http.get(`${BASE}/api/lots`, params);
  check(lots, { 'liste des lots': (r) => r.status === 200 });
  const queue = http.get(`${BASE}/api/inspections?status=pending`, params);
  check(queue, { 'file de validation': (r) => r.status === 200 });
  sleep(0.2);
}
