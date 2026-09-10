# UCR Scheduler

Build conflict-free UCR schedules, rank them by preference, and browse them on a calendar. The frontend, API, scheduling engine, and SQLite database all run locally from this repository. No Supabase, Postgres, Vercel account, API keys, or creator-owned services are required. Existing `.env` credentials are not used.

## Quick start

Install Python 3.10+, uv, and Node.js 22.12+ (or 20.19+), then run from the repository root:

```sh
npm run setup
npm run dev
```

Open http://127.0.0.1:5173. This launches both the Vue frontend and Python backend; Ctrl+C stops both. The frontend proxies `/api` to the local backend on port 8000. No environment file or database migrations are needed.

For a single server serving the compiled app:

```sh
npm run build
npm start
```

Open http://127.0.0.1:8000. API documentation is at http://127.0.0.1:8000/docs. A static-only host cannot run the Python API; use this start command on a machine with Python and uv.

## Course data and offline use

The first request for a course in a term fetches that subject from UCR's public registration website without login credentials. Internet access and an available UCR registration service are required for uncached data. The app never substitutes invented schedules when UCR is unavailable.

Fetched data persists in `backend/data/scheduler.sqlite3`, which is automatically created and ignored by Git. Previously fetched courses work without internet, including after restarting. Sections are isolated by term, even when CRNs repeat. The cache is a snapshot: enrollment and availability may become outdated. Verify registration details with UCR.

To refresh all data, stop the app and remove `backend/data/scheduler.sqlite3`; the next request fetches fresh data. To move your cached data to another machine, stop the app on both machines and copy that file into the same location. No cloud database export or credentials are needed. The old Alembic migrations describe the original hosted database and are not part of local setup.

## Usage

1. Enter course codes, such as `CS061`, `CS111`, and `ECON002`.
2. Select the term and ranking preferences.
3. Click **Fetch Courses**.
4. Browse schedules with **Prev / Next**, or **Copy CRNs** for registration.

If UCR is unavailable, the app reports that data could not be fetched. If the local server cannot be reached, restart with `npm run dev` from the repository root.

## Validation

```sh
npm test
npm run build
```

Automated tests use an isolated SQLite database and mocked upstream responses; they do not require network access or credentials. Legacy `backend/test_*.py` files are manual experiments from the original project, some of which require live data.

## API

`POST /api/schedule`

```json
{
  "courses": ["CS061", "CS111", "ECON002"],
  "term_code": "202640",
  "primary": "latest_start_time",
  "secondary": ["fewest_gaps"],
  "limit": 20
}
```

`GET /api/health` reports local server health.

## License

MIT
