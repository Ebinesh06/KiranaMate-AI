# NEARLY deployment notes

## Render backend

The root `render.yaml` describes the FastAPI Web Service. Its build command is:

```text
pip install -r requirements.txt
```

Its start command is:

```text
uvicorn main:app --host 0.0.0.0 --port $PORT
```

The service health check uses `/api/health`. The Render config does not provision
a disk or contain credentials.

Set these Render environment variables:

- `AI_PROVIDER=gemini`
- `GEMINI_API_KEY` (secret; set in the Render dashboard)
- `GEMINI_MODEL=gemini-3.8-flash` (optional; this is also the default)
- `WHATSAPP_MODE=demo` (the Render blueprint keeps sends simulated)
- `CORS_ORIGINS=https://frontend-1tx9.vercel.app,http://localhost:5173,http://127.0.0.1:5173`
- `DATABASE_PATH` (optional; use the mounted path if persistent storage is configured)

For rollback, set `AI_PROVIDER=ollama`. The Render service must then be able to
reach an Ollama server; Ollama is not provisioned by this configuration.

To configure real Meta test sends instead, explicitly set `WHATSAPP_MODE=real`
and configure `META_WHATSAPP_ACCESS_TOKEN`, `META_WHATSAPP_PHONE_NUMBER_ID`,
`META_WHATSAPP_API_VERSION`, `META_WHATSAPP_TEST_RECIPIENT`,
`META_WHATSAPP_TEMPLATE_NAME`, and `META_WHATSAPP_TEMPLATE_LANGUAGE`. Store the
access token as a secret and use only a separately verified Meta test
recipient. Do not copy a seeded customer's phone number into the recipient.

## Database persistence

SQLite defaults to `database/kirana.db` for local development. Set
`DATABASE_PATH` to an absolute file path to select another database. Startup
creates the parent directory and initializes schema only when needed. The
initializer uses `CREATE TABLE IF NOT EXISTS` and `INSERT OR IGNORE`, and does
not delete or replace existing rows. On a new database it seeds demo products,
customer/reward accounts, and sample order history. It can also add sample
history when an existing database has no orders but has the expected seed
products and accounts; review this behavior before pointing production at an
empty or partially provisioned database.

Render's default filesystem is ephemeral. Data stored in SQLite there can be
lost during redeploys, restarts, or instance replacement. For durable production
data, configure a Render persistent disk and point `DATABASE_PATH` at its mount
(for example, `/var/data/kirana.db`), or migrate to a managed database. No
persistent disk is assumed or provisioned here. SQLite is not appropriate for
multiple concurrently writing service instances.

## Vercel frontend

Set the Vercel project root directory to `frontend`. Use `npm run build` as the
build command and `dist` as the output directory.

Set `VITE_API_URL` to the Render service base URL, for example
`https://<render-service>.onrender.com`. Do not include an endpoint path; the
frontend adds `/api/...` to requests and strips a trailing `/api` if one is
provided accidentally. Without `VITE_API_URL`, local development uses
`http://127.0.0.1:8000`.

`frontend/vercel.json` rewrites browser-history routes to `index.html`, so
direct navigation to React Router paths works after deployment.
