# peak: anonymous leads

Holds only anonymous lead ids (rule 2). A confidential OIDC client of dir with a
backend-for-frontend session: the browser never sees a token (DESIGN.md D2).

Not implemented yet. Database: `seeds/peak`.

peak reads its projected token from `SA_TOKEN_FILE` on every call to dir, never keeping the
contents: the kubelet rewrites the file before the token expires, and a recreated pod gets a
new one. It fetches dir's metadata and keys from `DIR_METADATA` (dir's internal port) and
requires `iss` to be `DIR_ISSUER`.

## Public (`https://peak.localtest.me`)

| Endpoint | Behaviour |
|---|---|
| `GET /login?return_to=/` | Creates `state`, `nonce` and a PKCE verifier, and redirects to dir's `/authorize` (`client_id=peak`, `redirect_uri=https://peak.localtest.me/callback`, `scope=openid`). Sets `__Host-peak_login` (`Secure`, `HttpOnly`, `SameSite=Lax`, path `/`, 10 min) to a random value and stores its hash with the attempt. `return_to` must be a local path. |
| `GET /callback` | Needs the `__Host-peak_login` cookie of the browser that started this `state`; without it, or with another one, 400 and the attempt is deleted (no login CSRF). Checks `state`; redeems the code at dir's internal `/token`, authenticated with the pod's projected token; verifies the ID token (`iss`, `aud=peak`, `nonce`, signature). Stores the access and refresh tokens in `session` (not the ID token). Clears `__Host-peak_login`, sets `__Host-peak_session` (`Secure`, `HttpOnly`, `SameSite=Lax`, path `/`), and redirects to `return_to`. dir's `error=access_denied` becomes 403 JSON `{"error": "access_denied"}`. |
| `POST /logout` | Needs `Origin: https://peak.localtest.me`. Revokes the session's refresh token at dir (`/revoke`, back channel), deletes the session, and answers 303 to dir's `end_session_endpoint` with `client_id=peak`, `post_logout_redirect_uri=https://peak.localtest.me/signed-out` and a `state`. Never an `id_token_hint`: no token goes through the browser. |
| `GET /signed-out` | 200 `{"signed_out": true}` |
| `GET /api/me` | `{"sub", "name", "roles": [...]}`, from introspection |
| `POST /add` | The lead ingestor (DESIGN.md section 11, and the exception in D7). `Authorization: Bearer <dir token>`, body `{"external_ref": "<1–128 chars>", "visits": <int ≥ 1>, "pages": <int ≥ 1>}`. Introspected at dir: must be active, `aud=peak`, scope containing `leads:add`, no `sub`, no `act`. Answers `202 {"status": "added"}` and **stores nothing** in this example. No id, no count, nothing about other leads in the answer. A session cookie is ignored here (no cookie auth, so no CSRF). Missing token: 401 with `WWW-Authenticate: Bearer`; inactive: 401; any other token: 403 `insufficient_scope`; bad body: 422. |
| `GET /api/leads` | See below |
| `GET /healthz` | 200 |

Every `/api/*` request introspects the session's access token at dir; inactive → 401
(and the session row is deleted), no role in `peak` → 403, dir unreachable → 503. A session
unused for `SESSION_IDLE_SECONDS` is deleted and gets 401. Responses carry
`Cache-Control: no-store`.

### `GET /api/leads`

```json
{
  "leads": [
    {"id": "L-1001", "visits": 4, "pages": 11, "first_seen": 1797000000,
     "sales": {"status": "mine", "name": "…", "phone": "…", "email": "…"}},
    {"id": "L-1002", "visits": 2, "pages": 5, "first_seen": 1797003600,
     "sales": {"status": "claimed_by_other"}},
    {"id": "L-1004", "visits": 1, "pages": 2, "first_seen": 1797010800,
     "sales": {"status": "unclaimed"}}
  ],
  "sales_view": "available"
}
```

`sales` comes from sales's `/internal/contacts`, fetched for this request with a token exchanged
at dir for the viewer (rule 6). When dir refuses the exchange (the viewer has no role in sales,
or the delegation grant is disabled), every `sales` is `null` and `sales_view` is
`"unavailable"`. When sales is down, `sales_view` is `"error"`. Nothing from sales is stored.

## Internal (`https://peak.peak.svc.cluster.local:9443`, sales only)

| Endpoint | Behaviour |
|---|---|
| `GET /internal/leads` | `Authorization: Bearer <dir token>`. Introspected at dir; must be active, `aud=peak`, `client_id=sales`, scope `leads:read`, no `act`, no `sub`. Returns `{"lead_ids": [...]}`. Anything else, the ingestor's `leads:add` token included: 401 (inactive) or 403. |

## Test hooks (`http://peak.hooks:8081`, only when `TEST_BIND` is set; the harness only)

A real deployment never sets `TEST_BIND`. The hooks exist so the tests can show that a change
in peak's own data reaches every view on the next request.

| Endpoint | Behaviour |
|---|---|
| `POST /_test/leads` | `{"id", "visits", "pages"}`: insert a lead |
| `DELETE /_test/leads/{id}` | Delete it |
| `POST /_test/sessions/idle` | `{"seconds": n}`: move every session's last use `n` seconds into the past |
