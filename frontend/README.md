# Frontend

Run `npm run setup` and `npm run dev` from the repository root to start the complete application. See the root README for setup, production serving, and offline cache behavior.

The browser uses `/api/schedule` on the same origin. Vite proxies `/api` to the local Python server during development; in production Python serves the built frontend. No `VITE_API_BASE_URL` or credentials are required.
