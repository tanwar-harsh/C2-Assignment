# Demo console

Next.js (App Router, Tailwind) front end for the Secure Knowledge Assistant. It is a client of the API and adds no access-control logic. Demo console: uses seeded test keys.

Raw keys stay server-side: route handlers read `SKA_TEST_KEYS_PATH` and the browser only sends a persona name.

| Env | Default |
| --- | --- |
| `SKA_API_URL` | `http://localhost:8000` |
| `SKA_TEST_KEYS_PATH` | `../var/secrets/test_keys.env` |
| `SKA_AUDIT_LOG_PATH` | `../var/log/audit.jsonl` |

```bash
npm install && npm run dev   # http://localhost:3000, API on :8000
npm test && npm run lint && npm run build
```

Routes: `POST /api/ask`, `GET /api/sources?persona=`, `GET /api/audit?limit=`, `GET /api/health`.
