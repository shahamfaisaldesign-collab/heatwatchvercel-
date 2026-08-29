# HeatWatch — Vercel build

This is a Vercel-compatible port of the HeatWatch dashboard. The original
`heatwatch_server.py` is a single long-running process that keeps live
FortyGuard results in memory (`LIVE`, `EXCEEDANCE` dicts) while a background
thread polls for completion. Vercel's serverless functions don't work that
way — every request can hit a fresh, stateless instance with no shared
memory — so this version is restructured accordingly:

- `public/` — the static HTML pages and the bundled Concho County demo
  GeoJSON, served directly by Vercel's CDN. No Python involved.
- `api/health.py` — `GET /api/health`
- `api/analysis/index.py` — `GET /api/analysis` (bundled demo data) and
  `POST /api/analysis` (submit a new live FortyGuard heatmap job)
- `api/analysis/[id].py` — `GET /api/analysis/<id>?start_date=YYYY-MM-DD`,
  checks the job status **directly against FortyGuard's own status
  endpoint** each time (FortyGuard already tracks this server-side, so no
  local cache is needed)
- `api/exceedance/index.py`, `api/exceedance/[id].py` — same pattern for the
  exceedance ("hours above threshold") analysis

## The one real behavior difference

Because nothing is cached between requests, a completed live analysis is
**not persisted anywhere** — the dashboard shows you the result (mean/max/
level, or exceedance hours) the moment it completes, but it won't reappear
if you refresh the page or come back later. On Render/locally, the original
server kept it in memory for the life of the process. If you want completed
live runs to persist across visits, that requires adding an external store
(e.g. Vercel KV / Upstash Redis) — happy to add that if you want it.

Everything else — the bundled Concho County demo, the security allowlist
(only `public/` files are ever served), and keeping `FORTYGUARD_API_KEY`
server-side — works the same as the original.

## Deploy

1. Push this folder to a GitHub repo (or the root of your existing one).
2. Go to vercel.com → **Add New → Project** → import the repo.
3. Vercel auto-detects `vercel.json` and the `api/` functions — no build
   command needed.
4. In **Settings → Environment Variables**, add `FORTYGUARD_API_KEY` (and
   optionally `FORTYGUARD_BASE_URL`).
5. Deploy. Your dashboard is at `https://<your-project>.vercel.app/`.

## Local testing

```bash
npm i -g vercel
cp .env.example .env   # fill in your real key
vercel dev
```
