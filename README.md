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

Fetched data persists in `backend/data/scheduler.sqlite3`, which is automatically created and ignored by Git. Sections are isolated by term, even when CRNs repeat. Seat counts older than five minutes refresh on the next search. **Refresh UCR seat counts** forces an update immediately. Refreshes update existing sections and meetings and remove sections no longer returned for that subject and term.

Existing databases are upgraded automatically without clearing saved data; older seat snapshots refresh on the next search. If UCR is unavailable, disable the open-seat filter to view cached schedules, labeled as unverified when stale. Filtering for open seats requires current counts. To move your cached data to another machine, stop the app on both machines and copy the database into the same location. The old Alembic migrations describe the original hosted database and are not part of local setup.

## Usage

1. Enter course codes, such as `CS061`, `CS111`, and `ECON002`.
2. Select the term and ranking preferences.
3. Click **Fetch Courses**.
4. Browse schedules with **Prev / Next**, or **Copy CRNs** for registration.

By default, schedules require positive **unreserved** seats, enrollment below capacity, and no existing waitlist queue for every required section. Reserved seats are displayed separately and never treated as available to everyone. **Also include waitlist opportunities** permits general waitlist space, including a full lecture linked to a lab/discussion with a waitlist. UCR places waitlists on only one linked activity; these schedules are planning possibilities, not enrollment guarantees. Uncheck **Only include unreserved open seats** to inspect all sections, including reserved-only, full, and unknown options. The preview includes reserved/unreserved capacities, waitlist counts, and the snapshot timestamp. Confirm individual eligibility in R’Web. See [UCR waitlist guidance](https://registrar.ucr.edu/registering/waitlist).

Rate My Professors lookup is enabled by default. The backend reads public search pages for [UCR (school 1076)](https://www.ratemyprofessors.com/school/1076), verifies the school and a unique normalized full-name match, and caches results for 24 hours. Banner’s “Last, First” names are converted for matching. Ambiguous, missing, and unrated professors remain unknown with links to check RMP. If RMP is unavailable, schedules still work; previously cached ratings are labeled stale, and failures are retried after five minutes. Large searches look up at most 32 uncached names per request; fetch again to fill deferred results. This integration depends on the public page format, not an official API.

Choose **Highest professor rating** as the main ranking or an additional preference. All eligible instructors are looked up before limiting results. Optional 1–5 scores under **Professor ratings and optional overrides** override RMP values and persist in this browser; clear them to use automatic values. Ranking averages rated instructors once per instructor, omits unknown ratings, and places entirely unrated schedules last when comparing ratings. Main preferences take precedence over additional preferences. Disable automatic lookup if desired.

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
  "limit": 20,
  "open_only": true,
  "include_waitlist": false,
  "refresh_data": false,
  "use_rmp": true,
  "professor_ratings": {}
}
```

`GET /api/health` reports local server health.

`highest_professor_rating` is accepted in `primary` or `secondary`. `professor_ratings` supplies manual overrides keyed by instructor display name (case/whitespace normalized). Responses include eligible `instructors`, `professor_details`, and `warnings`. Each section includes its nullable rating, source (`rmp` or `manual`), profile/review details, raw `reservedSeatSummary`, waitlist counts, derived reserved/unreserved seat counts, and availability status/freshness. `include_waitlist` only changes filtering when `open_only` is true.

## License

MIT
