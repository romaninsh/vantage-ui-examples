# Notes

## Performance (2026-12-16, sample data, release build)

| page or screen | queries on open | slowest query | settled | changes |
|---|---|---|---|---|
| Табло писков (desktop) | 3: satellite list, KPI row, chart | 17 ms | under 1 s | KPI refresh 5 s → 15 s |
| Спутники (desktop) | 1 window | 10 ms | under 1 s | none |
| Web `/` (api `public`) | 2: satellites, board_kpis | 6 ms | under 1 s | board_kpis refresh 5 s → 30 s |

- Idle: only the declared KPI refreshes poll (one query per 15 s on the desktop, per 30 s per web client). Satellite rows are live from SurrealDB and cost nothing while idle.
- No stalls since the project opened; no sign-in (the API is public, `auth: none`).
