# UCR Scheduler

Plan a UCR quarter with live seat counts. Pick courses, get every workable schedule ranked by what you care about, see how full each section is and how fast it is filling, and get told when a seat opens.

Everything runs on your machine: a Vue frontend, a Python API, and one SQLite file. No accounts, API keys, or hosted services.

## Quick start

Requires Python 3.10+, [uv](https://docs.astral.sh/uv/), and Node.js 22.12+ (or 20.19+).

```sh
npm run setup
npm run dev
```

Open http://127.0.0.1:5173. For a single server with the compiled app, run `npm run build && npm start` and open http://127.0.0.1:8000.

## What it does

- **Live terms and courses.** Terms come from UCR, defaulting to the one open for registration. Search by code (`cs 111`) or title (`linear algebra`).
- **Best schedules.** Conflict-free combinations ranked by adjustable weights: start and end times, gaps, days on campus, professors, seat safety, and finals spread.
- **Rules.** Times, days off, busy blocks, breaks, lunch, delivery, unit limits, optional courses, and pinned, excluded, or already-enrolled sections.
- **Explanations.** When nothing works, it says why and suggests only changes it has checked will work.
- **Seats and waitlists.** Reserved seats, waitlist queues, recent trends, and how full the course ran in earlier terms.
- **Seat watching.** Watched sections are polled every minute while the server runs, with browser alerts and optional macOS notifications.
- **Finals.** Dates come from the registrar's matrix, and overlapping finals are avoided.
- **Explore.** Find courses by subject, breadth requirement, or title that fit around your schedule.

## Know before you rely on it

- The app never registers for you. Copy the CRNs into R'Web, which has the final say on eligibility, prerequisites, and reserved seats.
- Counts are a snapshot. They refresh after five minutes, or on demand at most every 20 seconds per course. Watching stops when the server stops.
- Reserved seats are not treated as open unless you say you qualify for that course. UCR does not publish who each reservation is for.
- A full lecture with no waitlist of its own can be reached through a linked discussion or lab [waitlist](https://registrar.ucr.edu/registering/waitlist). That is a possibility, not a guarantee.
- Seat safety is a heuristic based on open seats and queue length, not a probability.
- Finals follow the registrar's published patterns. Unlisted patterns show no final; confirm with the [registrar](https://registrar.ucr.edu/registering/plan-for-final-exams).
- Ratings come from public Rate My Professors pages and are shown only for a unique name match at UCR. You can override any of them.
- Large searches (beyond about 40,000 combinations) examine the most promising schedules rather than every one, and say so.

If UCR is unreachable, saved data is shown and marked unverified. Data lives in `backend/data/scheduler.sqlite3`; older databases upgrade automatically.

## Development

```sh
npm test        # offline; upstream services are mocked
npm run build
```

| Path | Role |
| --- | --- |
| `backend/app/scraper` | Client and parser for UCR's public class search |
| `backend/app/ingestion` | Snapshots, seat history, and change events |
| `backend/app/scheduler` | Bundles, solver and scoring (`engine.py`), constraints and diagnosis (`planner.py`) |
| `backend/app/watcher.py` | Background polling and notifications |
| `backend/app/finals.py`, `professors.py`, `catalog.py`, `explore.py` | Finals, ratings, course search, course discovery |
| `backend/app/routes` | HTTP API, documented at `/docs` while the server runs |

`backend/alembic` describes the original hosted database and is not part of local setup.

## License

MIT
