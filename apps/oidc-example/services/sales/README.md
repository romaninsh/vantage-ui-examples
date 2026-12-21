# sales: who the leads are

Holds names and contact details, each recorded by the salesperson who claimed the lead
(rule 3), and event leads created directly (no peak id). Read-only in this example. Same
backend-for-frontend sign-in as peak, with `client_id=sales`.

Not implemented yet. Database: `seeds/sales`.

## Public (`https://sales.localtest.me`)

`/login`, `/callback`, `/logout`, `/signed-out`, `/api/me` and `/healthz` behave as peak's,
with the cookies `__Host-sales_login` and `__Host-sales_session`. Like peak, sales reads its
projected token from `SA_TOKEN_FILE` on every call to dir, and dir's metadata from
`DIR_METADATA`. Sessions idle for `SESSION_IDLE_SECONDS` end.

### `GET /api/leads`

For each request: introspect the session at dir (roles in `sales`), get a client-credentials
token from dir (`audience=peak`, `scope=leads:read`), fetch peak's `/internal/leads`, and apply
rule 4 for the signed-in person:

| Lead | Salesperson sees | Admin sees |
|---|---|---|
| peak lead, claimed by them | `{"id", "source": "peak", "status": "mine", "name", "phone", "email"}` | — |
| peak lead, claimed by someone else | `{"id", "source": "peak", "status": "claimed_by_other"}`: no other key at all | `"status": "claimed"`, contacts, `"claimed_by": {"id", "name"}` |
| peak lead, unclaimed | `{"id", "source": "peak", "status": "unclaimed"}` | the same |
| event lead they created | `{"id", "source": "event", "status": "mine", "event", "name", "phone", "email"}` | — |
| event lead someone else created | absent | `"status": "claimed"`, contacts, `"claimed_by"` |

A claim on an id peak no longer lists isn't shown. Peak down → 503 (no stale list).
`Cache-Control: no-store`.

## Internal (`https://sales.sales.svc.cluster.local:9443`, peak only)

| Endpoint | Behaviour |
|---|---|
| `POST /internal/contacts` | `Authorization: Bearer <exchanged token>`, body `{"lead_ids": [...]}` (at most 500). Introspected at dir: must be active, `aud=sales`, scope `contacts:read`, `act.client_id=peak`, with a `sub` holding a role in sales. Returns `{"leads": [...]}` with rule 4 applied **for `sub`**, using the peak-lead rows of the table above without `source`; ids it has no claim for are `unclaimed`; event leads never appear, even when named. A token without `act` (client credentials, or a user's own sales token) gets 403. |
