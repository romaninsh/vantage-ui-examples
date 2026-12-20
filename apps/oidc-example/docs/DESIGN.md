# Security model: dir / peak / sales with OIDC

Status: architecture design for a runnable example. No code.

Standards relied on:

- OpenID Connect Core 1.0 and Discovery
- OAuth 2.0 (RFC 6749): authorization code grant with PKCE (RFC 7636), client credentials
- Token Introspection (RFC 7662)
- Token Exchange (RFC 8693)
- JWT client assertions (RFC 7523)
- OAuth 2.0 for Browser-Based Apps (IETF BCP draft, "backend for frontend" pattern)
- Kubernetes bound, projected service-account tokens, and the cluster's service-account OIDC issuer (or the TokenReview API)
- Kubernetes NetworkPolicy

---

## 0. Decisions in one screen

| # | Decision |
|---|---|
| D1 | **dir is the federation point.** dir is the only OIDC relying party of Google, and the only OAuth/OIDC issuer that peak and sales trust. |
| D2 | **Backend for frontend (BFF).** Each app (peak, sales) is a confidential OIDC client of dir and keeps the tokens server-side. The browser holds only an `HttpOnly` session cookie for that app's host. No tokens in the browser. |
| D3 | **Opaque access tokens, introspected at dir on every request.** Tokens carry no roles. dir computes roles live from its own database at introspection time. Removing a role takes effect on the next request. |
| D4 | **Workloads authenticate to dir with Kubernetes projected service-account tokens** (audience `dir`, 10 min, pod-bound), sent in RFC 7523's client-assertion framing and checked with TokenReview on every call. dir advertises this as its own method, `kubernetes_service_account_jwt`, not `private_key_jwt`: the assertion's issuer is the cluster, not the client. There are no static client secrets in the cluster. |
| D5 | **Service-to-service calls carry dir-issued tokens only.** Neither peak nor sales ever validates a Kubernetes token or a Google token. Each app has one verifier: dir introspection. |
| D6 | **On-behalf-of uses RFC 8693 token exchange at dir**, gated by a delegation grant stored in dir (`peak may act for a user toward sales, scope contacts:read`). The exchanged token carries `sub=viewer` and `act=peak`. |
| D7 | **Separate public and internal ports.** Public port: browser routes, session cookie, behind the ingress. Internal port: bearer tokens only, reachable only from named namespaces. **One exception:** peak's `POST /add` takes a bearer token on the public port, because its caller (D8) is outside the cluster. It accepts no cookie, and only a token with scope `leads:add`. |
| D8 | **External workloads federate at dir.** A caller outside the cluster with no pod (the GitHub Actions lead ingestor) trades its platform's OIDC token at dir's public `/federation/token` (RFC 8693) for a short dir token. A federation rule pins exact claims and maps the caller to one app principal. peak still trusts only dir. See section 11. |

---

## 1. Components and identities

| Principal | Kind | How it proves who it is | Identifier used downstream |
|---|---|---|---|
| Romans, Denis, Peter, Anna | person | Signs in at Google (or the mock IdP). Google issues an ID token to dir. dir links it to a person record. | dir person id (`sub` in dir tokens), stable and never the email |
| Google / mock IdP | external OP | TLS plus its published JWKS. dir verifies ID token signature, `iss`, `aud`=dir's client id, `nonce`, `exp`, and `email_verified=true`. | `(iss, sub)` pair, stored in dir |
| dir | in-cluster OP and authorization server | Internal TLS certificate from a cluster CA. Signs its ID tokens with its own key, published at `/.well-known/jwks.json`. | issuer `https://dir.<domain>` |
| peak | workload and OIDC client | Projected SA token `system:serviceaccount:peak:peak`, audience `dir` | dir client id `peak` |
| sales | workload and OIDC client | Projected SA token `system:serviceaccount:sales:sales`, audience `dir` | dir client id `sales` |
| browser | user agent, untrusted | Nothing on its own. It holds a per-app session cookie (`__Host-`, `HttpOnly`, `Secure`, `SameSite=Lax`). | none |
| ingress | edge (namespace `ingress`) | TLS termination and host routing only. It makes no auth decisions. | none |

What dir holds (its own SQLite):

- `people`: id, email, google `(iss, sub)` (bound on first sign-in), active
- `apps`: `peak`, `sales`, and their Kubernetes SA identity (`namespace/serviceaccount`)
- `roles`: (person, app, role), for example `peter/sales/salesperson`, `peter/peak/viewer`, `romans/*/admin`
- `client_grants`: client app → target app, with scope. One row: `sales → peak : leads:read`.
- `delegation_grants`: actor app → target app, with scope, on behalf of users. One row: `peak → sales : contacts:read`.
- `tokens`: hash, kind, sub, client, aud, act, scope, parent token, exp, revoked
- `sso_sessions`

dir is the only place where access is granted or removed. That covers people's roles, service grants and delegation grants.

## 2. Trust chains per hop

### 2.1 Browser → app (public port)

| | |
|---|---|
| Presented | Session cookie for that app's host |
| Issued by | The app itself, after an OIDC code flow with dir |
| Receiver verifies | The session exists in the app's own store. It then **introspects** the session's dir access token at dir (2.2). |
| Receiver then trusts | Only what introspection returns *now*: `active`, `sub`, and roles in *this* app |

The sign-in that creates the session is bound to the browser that started it: `/login` sets a
short `__Host-` cookie and stores its hash with `state`, and `/callback` accepts the code only
with that cookie. Without it, an attacker could start a sign-in, stop at the callback, and send
the link to a victim, who would end up signed in as the attacker (login CSRF). dir binds its
own upstream sign-in to Google the same way.

### 2.2 App → dir (introspection, token, token exchange; dir internal port)

| | |
|---|---|
| Presented | Client assertion: the app's projected SA token (aud `dir`). For introspection and exchange, also the token in question. |
| Issued by | The Kubernetes API server (the cluster SA issuer) |
| dir verifies | The signature against the cluster issuer JWKS, `aud=dir`, `exp`, and, with a TokenReview call on every request, that the bound pod still exists. It maps `namespace/serviceaccount` to an app in `apps`. For introspection: the caller must be in the token's `aud`, otherwise dir answers `active=false` (RFC 7662 §4). |
| dir then trusts | That the caller is that app, and nothing more |
| App trusts dir by | Internal TLS from the cluster CA, plus NetworkPolicy |

### 2.3 sales → peak (as the sales service, rule 5)

| | |
|---|---|
| Presented | `Authorization: Bearer <opaque>`, obtained by sales from dir through the client-credentials grant, authenticated as in 2.2. `aud=peak`, `scope=leads:read`, no `sub` user, 5 min. |
| Issued by | dir, only because `client_grants` has `sales → peak : leads:read` |
| peak verifies | It introspects at dir: `active`, `aud=peak`, `client_id=sales`, `scope ⊇ leads:read`, no `act` |
| peak then trusts | "The sales service may list lead ids." It returns all ids and nothing else (peak has nothing else). |

### 2.4 peak → sales on behalf of a viewer (rule 6)

| | |
|---|---|
| Presented | `Bearer <opaque>`, obtained by peak from dir through token exchange: `subject_token` = the viewer's current peak access token, `actor_token` = peak's SA token. Result: `sub=<viewer>`, `act={client: peak}`, `aud=sales`, `scope=contacts:read`, 60 s, `parent` = subject token. |
| Issued by | dir. Preconditions: the subject token is active and was issued to the client `peak` (peak can only exchange tokens it legitimately holds); `delegation_grants` has `peak → sales : contacts:read`; the viewer still has a role in peak **and** in sales. |
| sales verifies | It introspects at dir: `active` (dir also re-checks that the parent token is active and the grant still exists), `aud=sales`, `act.client=peak`, `scope=contacts:read`, and the viewer's **sales** roles, computed live |
| sales then trusts | That the viewer is the named person, with their current sales role. It applies rule 4 exactly as for a direct request, restricted to the requested peak lead ids. It never returns event leads on this endpoint. |

### 2.5 dir → Google

dir uses the standard OIDC code flow with PKCE as a confidential client. The Google client secret, or a private-key client assertion where the provider supports it, exists **only** in the `dir` namespace.

## 3. Open choice: direct-to-IdP vs dir as federation point

| Criterion | Apps talk to Google directly | **dir federates** |
|---|---|---|
| Google client registrations and secrets | One per app, held in each namespace | One, held in dir |
| Rule 1 enforced | By each app, after login, by asking dir. A buggy app lets people in. | By dir, before any app gets a token |
| Revocation and role removal | Each app must ask dir per request anyway. Google tokens can't be revoked by dir. | dir issues and introspects its own tokens, so revocation is one place |
| On-behalf-of | A Google ID token has `aud` = peak's client id. Sales can't accept it without breaking audience rules, and Google won't do token exchange for us. | dir does RFC 8693 itself |
| Service identities | A separate mechanism from user identity | The same issuer for users and services. Apps have one verifier. |
| Swapping or mocking the IdP | Touches every app | Touches dir only |
| Cost | No hop at sign-in | dir is on the critical path for sign-in and every request. That is needed anyway under rule 8 (§8). |

**Decision: dir federates.** Under the no-caching rule, the apps must consult dir per request anyway. Given that, letting them also handle Google tokens only adds a second trust root, with no gain. The on-behalf-of requirement can't be met cleanly with Google-issued tokens.

## 4. Service-to-service identity in Kubernetes

- Each Deployment runs under its own ServiceAccount (`peak/peak`, `sales/sales`, `dir/dir`) with `automountServiceAccountToken: false`. It mounts a **projected** token volume with `audience: dir` and `expirationSeconds: 600`. The kubelet rotates the token. The token is bound to the pod, so deleting the pod invalidates it.
- The token is used only as an RFC 7523 client assertion to dir. Because its audience is `dir`, the API server, peak and sales all reject it.
- dir verifies it in one of two ways:
  - (a) **TokenReview** with `audiences: [dir]`. dir's SA needs `system:auth-delegator`. This checks the pod binding live.
  - (b) Signature against the cluster's service-account issuer discovery document and JWKS. This needs no API call.

  **Pick:** both, on every call. The signature check is local and refuses junk cheaply; TokenReview is the only check that sees the pod binding, so without it a token stolen from a deleted pod would keep authenticating introspection for up to 10 minutes. It costs one extra in-cluster call per dir request (section 8). Public keys are key material, not another component's data, so rule 8 doesn't stop dir keeping them.
- The request uses RFC 7523's framing (`client_assertion_type=…:jwt-bearer`), as the big clouds' workload identity federation does, but not its `private_key_jwt` profile (RFC 7523 §3 wants `iss` and `sub` to be the client id). dir names the method `kubernetes_service_account_jwt` in its metadata, so no client library mistakes it for `private_key_jwt`.
- dir's `apps` table maps `system:serviceaccount:<ns>:<sa>` to the app. This is the "dir knows the Kubernetes workloads" requirement. A new workload has no rights until dir lists it.
- mTLS (a mesh, or cert-manager certificates) is **optional defence in depth** for transport. Identity and authorization never depend on it. If added, RFC 8705 certificate-bound tokens could tie dir tokens to the caller's certificate. The example omits this.

## 5. Acting on behalf of a person (rule 6)

| Option | Sales learns the viewer from | Problem |
|---|---|---|
| peak calls as itself, with header `X-User: peter` | peak's word | A compromised peak reads every salesperson's contacts. Rejected. |
| Forward the viewer's peak token to sales | The token | Wrong audience. Sales would have to accept tokens meant for peak, which is a confused deputy: anything peak sees can replay into sales. Rejected. |
| Delegation grant in dir only (peak asks dir "is Peter viewing?") | dir, but keyed on a name peak supplies | dir can't tell whether Peter is actually in a request at peak. Same weakness as the header. |
| **RFC 8693 token exchange, gated by a delegation grant in dir** | A dir token derived from the viewer's live token | Chosen |

Why sales can trust it:

- dir mints the exchanged token only against a subject token that dir itself issued **to peak** for that viewer, and that is still active. peak can't produce a token for Denis unless Denis currently has a live session at peak.
- The `delegation_grants` row is the explicit, revocable statement that peak may ask sales anything on a person's behalf, and only `contacts:read`.
- `act` makes the delegation visible: sales can refuse delegated tokens on any endpoint except the one delegated endpoint, and audit "peak for Peter".
- The 60 s lifetime, the parent-token link and introspection on use mean that a sign-out or role removal kills the chain on the next call.

If the viewer has no sales role, dir refuses the exchange, and peak shows lead ids without contacts. Nobody in the seed data hits this case. It is listed in the checks.

The sales delegated endpoint takes a list of peak lead ids and returns the rule-4 view of each one, with event leads excluded: `mine` (name + contacts), `claimed_by_other` (no claimer), or `unclaimed`.

## 6. Request flows

### (a) Peter signs in to sales and lists leads

1. Browser `GET sales/` has no session. sales redirects to `dir/authorize?client_id=sales&response_type=code&code_challenge=…&state&nonce`.
2. dir has no SSO session, so it redirects to Google `/authorize` (dir's client id, PKCE, state, nonce).
3. Peter authenticates at Google. Google redirects to `dir/callback?code`.
4. dir exchanges the code with Google and verifies the ID token. It finds the person by `(iss, sub)`; on first sign-in it falls back to the verified email and binds `(iss, sub)`.
5. dir checks rule 1: Peter has a role in `sales`. Otherwise it returns `access_denied` and issues no code. dir sets its SSO cookie and redirects to `sales/callback?code`.
6. sales calls `dir/token` with the code and PKCE verifier, plus its SA client assertion. It gets a dir ID token (JWT; it verifies `iss`, `aud=sales`, `nonce`) and an opaque access token (`aud=sales`, 15 min) with a refresh token. sales stores these in its session table and sets its cookie.
7. Browser `GET sales/api/leads` with the cookie:
   1. sales → dir introspect (Peter's token). Result: active, `sub=peter`, sales roles `[salesperson]`.
   2. sales → dir `/token` (client credentials, `aud=peak`). sales may reuse this credential until it expires.
   3. sales → peak internal `GET /internal/leads` with the bearer token.
   4. peak → dir introspect. Result: `client=sales`, `scope=leads:read`.
   5. peak returns 5 lead ids from its SQLite.
   6. sales left-joins the ids against its own claims table and applies rule 4 for `peter`. It adds event leads where `created_by=peter` (none).
   7. sales returns: 1 `mine`, 2 `claimed_by_other`, 2 `unclaimed`.

### (b) Peter opens peak

1. Sign-in as in (a) steps 1–6 with `client_id=peak`. dir already has an SSO session, so there is no Google prompt. dir checks Peter's role in `peak` (viewer).
2. Browser `GET peak/api/leads`:
   1. peak → dir introspect. Result: `sub=peter`, peak roles `[viewer]`.
   2. peak reads 5 lead ids from its own DB.
   3. peak → dir token exchange (subject = Peter's peak token, actor = peak SA token, `audience=sales`, `scope=contacts:read`). dir checks the grant and Peter's sales role, then issues a 60 s token.
   4. peak → sales internal `POST /internal/contacts {lead_ids:[5]}`.
   5. sales → dir introspect. Result: `sub=peter`, `act=peak`, sales roles `[salesperson]`.
   6. sales applies rule 4 and returns 1 `mine` with contacts, 2 `claimed_by_other`, 2 `unclaimed`.
   7. peak merges the result into its response. Nothing is stored.

### (c) Anna lists leads in sales

Same as (a). Introspection returns `sub=anna`, `[salesperson]`. sales calls peak **as sales** (rule 5), so Anna's lack of a peak role doesn't matter. Result: 5 peak ids (3 `claimed_by_other`, 2 `unclaimed`) plus Anna's event leads with contacts. If Anna tries `peak/`, dir refuses at `/authorize` (rule 1) and peak never sees a token.

### (d) Romans

- **In sales:** introspection returns `[admin]`. sales returns all 5 peak leads with every claim's contacts and the claimer, plus all event leads with their creator.
- **In peak:** introspection returns `[admin]`. The exchanged token says `sub=romans` and sales sees `admin`, so all 3 claimed leads come back with contacts. Event leads still don't appear in peak, because peak lists only peak ids.

### (e) Signing out

1. Browser `POST sales/logout` (Origin checked). sales revokes its refresh token at dir's internal `/revoke`, deletes its session, and redirects to dir's `/logout` with `client_id=sales`, the registered `post_logout_redirect_uri` and a `state`. There is no `id_token_hint`, so no token passes through the browser's address bar or history.
2. dir can't tie a request without `id_token_hint` to a client's token, so, as RP-Initiated Logout 1.0 asks, it answers with a JSON confirmation. The frontend posts it back to dir as JSON, with a CSRF value bound to the SSO session and dir's `Origin`, which also stops a third-party page from signing people out.
3. dir ends the SSO session, revokes every token issued under it (peak's too), and redirects to `sales/signed-out`.

## 7. Network boundaries (NetworkPolicy, default deny in each namespace)

| From | To | Port | Purpose |
|---|---|---|---|
| `ingress` | `dir` | public 8080 | `/authorize`, `/callback`, login UI, `/.well-known/*` |
| `ingress` | `peak` | public 8080 | Browser routes |
| `ingress` | `sales` | public 8080 | Browser routes |
| `peak` | `dir` | internal 8443 | token, introspect, exchange, revoke; discovery and JWKS |
| `sales` | `dir` | internal 8443 | token, introspect, revoke; discovery and JWKS |
| `sales` | `peak` | internal 9443 | `/internal/leads` |
| `peak` | `sales` | internal 9443 | `/internal/contacts` |
| `dir` | kube-apiserver | 443 | TokenReview |
| `dir` | Internet (Google) | 443 | OIDC only. The only namespace with egress outside the cluster. |
| `dir` | Internet (GitHub's token issuer) | 443 | Discovery and JWKS for federation (section 11) |
| Internet (the ingestor) | `dir` public, `peak` public | 443 via `ingress` | `/federation/token`, then `POST /add` |

- The ingress never routes to internal ports.
- peak and sales have no Internet egress. Their only egress is to dir and to each other's internal port, plus DNS.
- Each SQLite file sits on a volume mounted only in its own namespace's pod.

## 8. No caching: what runs on every request, and the cost

**Interpretation.** Rule 8 forbids copies of another component's *data* and *decisions*. It does not cover a component's own *credentials* or public *key material*:

- Allowed: an app keeping the tokens issued to it, its own client-credentials token until expiry, JWKS.
- Forbidden: an app remembering "Peter is a viewer", the peak id list, or contacts.

**Access decisions are not cached.** A sign-in-time role answer held for a session would be a cached copy of dir's data, and role removal would wait for session expiry. So every inbound request is introspected at dir, and roles are computed at that moment. Self-contained JWTs with role claims are rejected for the same reason: they are signed caches.

| User request | Calls on the critical path |
|---|---|
| sales list | sales→dir introspect; sales→peak; peak→dir introspect; plus sales→dir token when its credential has expired. **3–4 hops.** |
| peak list | peak→dir introspect; peak→dir exchange; peak→sales; sales→dir introspect. **4 hops**, of which dir takes 3. |

Costs:

- **Latency:** roughly 1–3 ms per in-cluster hop. That is fine for this system.
- **Availability:** dir is a hard dependency of every request. Every app fails closed when dir is down. In production dir would need replicas and a shared store. SQLite limits dir to one writer replica; accept that for the example and say so.
- **Load:** dir handles 2–3 requests per user action, and makes one TokenReview call to the API server for each of them (section 4). At this system's size the API server doesn't notice; a busy system would measure it before anything else.
- **Freshness:** a role removed in dir takes effect on the next request, with no session expiry wait. Refresh tokens are re-checked against roles too.

## 9. Threat model

| Compromised / stolen | Attacker can | Limited by |
|---|---|---|
| **peak** | Read the anonymous lead ids (they are peak's own data). Lie to its users. Exchange the tokens of viewers **currently signed in to peak** for sales tokens, and read what *those* viewers may see. | Exchange needs a live subject token issued to peak, so no user can be invented. Scope is `contacts:read` only. Tokens last 60 s. Sales applies the viewer's rights, so peak can never get more than a signed-in viewer could see. peak has no route to sales's DB, and no grant to act toward any other app. |
| **sales** | Read all contacts (inherent: it is their owner). List peak ids (already allowed). | No delegation grant `sales → peak`. Users' sales tokens have `aud=sales` and are useless at peak. It can't introspect peak tokens. |
| **Stolen user session cookie** | Act as the user in that one app until logout, expiry or role removal | `__Host-`, `HttpOnly`, `Secure`, `SameSite=Lax`, idle timeout. Tokens are never in the browser (BFF). Removing the role in dir stops it on the next request. |
| **Stolen user access token** (from an app's memory) | Nothing directly: no endpoint accepts user access tokens as bearer tokens. Token exchange needs the issuing client's SA assertion. | Opaque, audience-bound, introspection-only, 15 min |
| **Stolen projected SA token** | Act as that app toward dir for up to 10 min: get client tokens (sales: read lead ids) or introspect | `aud=dir` only. Pod-bound and checked with TokenReview on every dir call, so useless everywhere once the pod is deleted. dir tokens already issued with it live out their own lifetime (5 min, or 60 s exchanged). dir's internal port is reachable only from the app namespaces. Exchange still needs a live user subject token. |
| **A sign-in link sent to a victim** (login CSRF) | Nothing | The callback needs the pre-login cookie of the browser that started the sign-in (section 2.1) |
| **Stolen dir-issued service token** (sales→peak) | Read anonymous lead ids for up to 5 min | Scope and audience. NetworkPolicy keeps peak's internal port reachable only from `sales`. |
| **Malicious salesperson (Peter)** | Learn that some leads are claimed by someone (allowed by rule 4). Read and export his own contacts. | All filtering is server-side in sales, keyed on the dir `sub` from introspection, never on a client-supplied id. The response omits claimer fields entirely (not just hides them). Asking peak for any id list still passes through his own rights. Event leads of others are absent, not hidden. |
| **Google / mock IdP** | Assert any email | dir binds `(iss, sub)` on first sign-in, so later sign-ins match on `sub`, not email. Optionally restrict the hosted domain. Rule 1 still applies through dir. |
| **The ingestor's dir token** (leaked from a workflow log) | Make peak say "added" for up to 5 min | Scope `leads:add` only: every other endpoint refuses it. No refresh token. Disabling the federation rule makes it inactive at once. |
| **Write access to the lead-feeds repository** | Run the ingest workflow, so add leads | Only the ingest job of `ingest.yaml` on `main`, in the `lead-ingest` environment, on a schedule or by hand, on GitHub-hosted runners. A pull request, another branch, another workflow file, a reusable workflow, another environment or a fork doesn't match. Protect `main` and that file with branch protection and CODEOWNERS, and limit the environment's deployment branches to `main`. |
| **Anyone on the internet** at `/federation/token` | Make dir do work | Rate-limited per source address; a token whose `iss` has no enabled rule is refused before dir fetches anything, so dir never connects to an address a caller chose |
| **A repository recreated or renamed under the same name** | Nothing | The rule pins `repository_id` and `repository_owner_id`, which GitHub never reuses |
| **dir** | Everything: it is the root of trust | Smallest component, no business data. The only holder of the IdP secret. The only namespace with Internet egress. Its writes are audit-logged. |

## 10. What the example must prove

The tests talk to the public APIs, through a session obtained by signing in as each person with the mock IdP. They check:

**Sales**

1. Denis: 5 peak leads; exactly 2 with name and contacts; 1 `claimed_by_other`; 2 `unclaimed`; 0 event leads.
2. Peter: 5 peak leads; 1 with contacts; 2 `claimed_by_other`; 2 `unclaimed`; 0 event leads.
3. Anna: 5 peak leads (with no peak role); 3 `claimed_by_other`; 2 `unclaimed`; all of her event leads with contacts.
4. Romans: 5 peak leads with all 3 claims' contacts and claimers, plus every event lead.
5. No `claimed_by_other` entry contains any name, contact or claimer field in the JSON.

**Peak**

6. Peter in peak: 5 lead ids; contacts for exactly 1.
7. Denis: contacts for exactly 2.
8. Romans: contacts for exactly 3.
9. No event lead appears in peak for anyone.
10. Anna's sign-in to peak is refused by dir. peak's session table has no row for Anna.

**Boundaries**

11. Remove Peter's `peak/viewer` role in dir. His next peak request (same session) gets 403.
12. Remove Peter's sales role. His sales request gets 403, and peak shows his lead ids with no contacts, because the exchange is refused.
13. Restore the roles. Access returns without signing in again, which shows that no decision was cached.
14. peak calling `/internal/contacts` with a client-credentials token (no `act`) gets 403.
15. Peter's peak access token presented to sales gets 401 (wrong audience).
16. sales attempting a token exchange toward peak is refused (no delegation grant).
17. peak introspecting a token with `aud=sales` gets `active=false`.
18. A delegated call naming Denis's lead ids on Peter's behalf returns them as `claimed_by_other`.
19. peak's SQLite schema has no name or contact columns.
20. With dir stopped, both apps fail closed (503), and no stale data is served.

**Ingestor** (section 11)

21. The ingest workflow's token becomes a `leads:add` token for peak, and `POST /add` answers "added".
22. Peak's lead list is unchanged afterwards (nothing is stored).
23. A token from another repository, branch, workflow file, event or runner, or a recreated repository with the same name, is refused.
24. A forged, expired, wrong-audience or replayed GitHub token is refused.
25. The ingestor's token is refused by every other endpoint: peak's lists, sales, introspection, and exchange.
26. Disabling the federation rule stops new exchanges and kills live tokens.

**Added after review**

27. A sign-in started in one browser can't be finished in another (login CSRF).
28. Signing out puts no token in any URL, and ends every app's session.
29. A deleted pod's token stops authenticating introspection too, not only token requests.
30. The apps keep working after their projected token rotates or their pod is recreated.
31. A viewer who loses their peak role can't have their token exchanged.
32. Disabling the delegation grant refuses new exchanges and kills exchanged tokens.
33. Switching a person off ends their open sessions on the next request.
34. A lead added to peak shows in both views on the next request (no copy anywhere).
35. An idle session ends.
36. Nobody signs in as the ingestor, and no workload authenticates as it.
37. Refresh tokens and codes aren't introspectable.
38. A code, a refresh token or a GitHub token sent several times at once works once (atomic single use).
39. A code is refused when rule 1 stopped holding between issue and redemption.
40. No port of dir other than its two listeners answers anyone outside its pod.

## 11. External workload: the lead ingestor

A GitHub Actions workflow in `acme/lead-feeds` pushes new leads into peak. It runs outside the
cluster, so it has no projected service-account token, and it must hold no static secret.

**Identity.** GitHub gives every workflow run a signed OIDC token (issuer
`https://token.actions.githubusercontent.com`, mocked as `gha-mock`) for an audience the
workflow names. Its claims say which repository (by name and numeric id), owner (by id), ref,
workflow file, event and runner type it is. That is the workload's identity, as a pod's
`system:serviceaccount:…` is inside the cluster.

**Federation at dir** (RFC 8693, as cloud providers' workload identity federation does):

```mermaid
sequenceDiagram
  participant W as workflow run
  participant G as GitHub OIDC
  participant D as dir (public)
  participant P as peak
  W->>G: token for aud=https://dir.localtest.me
  G-->>W: signed JWT (repository_id, ref, workflow_ref, event_name, …)
  W->>D: POST /federation/token (subject_token=JWT, audience=peak, scope=leads:add)
  D->>D: rate limit; an enabled rule for this iss?
  D->>G: discovery + JWKS (may be kept)
  D->>D: signature, aud, exp/iat, rule claims, jti unseen, client_grant
  D-->>W: opaque token (client_id=ingestor, aud=peak, scope=leads:add, 5 min)
  W->>P: POST /add (Bearer)
  P->>D: introspect
  D-->>P: active, client_id=ingestor, scope=leads:add, no sub
  P-->>W: 202 {"status": "added"}
```

| Hop | Presented | Receiver verifies | Receiver then trusts |
|---|---|---|---|
| workflow → dir `/federation/token` | GitHub's OIDC JWT, as `subject_token` | Signature against the issuer's JWKS; `iss` names an enabled rule; `aud` = the rule's audience; `exp`, `nbf`, `iat` within 10 min; every rule claim exact; `jti` unseen; `audience`/`scope` within the ingestor's `client_grant` | That this run is the ingest workflow on `main`, so it acts as `ingestor` |
| workflow → peak `POST /add` | dir's opaque token | Introspection: active, `aud=peak`, `leads:add`, no `sub`, no `act` | "The ingestor may add a lead." Nothing more. |

**Why at dir, not at peak.** peak keeps one verifier (dir introspection, D5) and no knowledge of
GitHub. Who may ingest is one revocable row in dir (`federation_rule`), next to every other grant.

**Why these claims.** `repository_id` and `repository_owner_id` don't change when a repository is
renamed and aren't reused after deletion, so a squatter on the old name doesn't match. `ref` and
`workflow_ref` limit it to one file on `main`, so a pull request (from a fork or not) or another
branch can't mint an ingestor token. `job_workflow_ref` is the file the job's steps come from,
so a job that calls a reusable workflow from elsewhere doesn't match. `environment` requires the
job to run in `lead-ingest`, a GitHub environment whose deployment branches are limited to
`main`; required reviewers there would also gate manual runs, at the price of approving every
scheduled one. `event_name` drops `pull_request` and `push` from untrusted paths.
`runner_environment` excludes self-hosted runners.

**The public endpoint.** `/federation/token` is on the internet, so dir rate-limits it per
source address and matches the token's `iss` against its enabled rules before fetching
anything: an unknown issuer costs one database lookup, and dir never connects to an address a
caller chose. The issuer's keys may be kept (key material) and are refetched on an unknown
`kid`, at most once a minute.

**Retries.** A GitHub token works once at dir (`jti`). A step that retries after a network error
asks GitHub for a new token; resending the old one is refused.

**Least privilege.** The ingestor is an app principal with one grant: `ingestor → peak : leads:add`.
It has no `sub`, so no person's rights apply; no refresh token; no delegation grant. `POST /add`
returns no ids and no counts, so the ingestor learns nothing about existing leads. It has no
workload and no `redirect_uri`, so it can't authenticate at dir's internal port and nobody can
sign in to it.

## 12. What the compose simulation doesn't prove

The example runs in docker compose. Passing its tests shows the services behave as designed;
it doesn't show a cluster is configured to match.

- **Network policy.** Compose isolates by network membership and by which address each
  listener binds. A real cluster needs default-deny NetworkPolicies per namespace with the
  edges of section 7, and the probes of `tests/test_80_network.py` re-run as labelled pods in
  each namespace.
- **Egress by name.** dir's egress is "Google and GitHub only". Plain NetworkPolicy works on IP
  ranges, so this needs FQDN policies (Cilium, Calico Enterprise) or an egress proxy with an
  allow-list.
- **Issuer discovery.** The API server serves `/openid/v1/jwks` to authenticated callers only by
  default. dir needs the `system:service-account-issuer-discovery` binding, or the managed
  cluster's public JWKS. dir also needs `system:auth-delegator` for TokenReview.
- **Issuer URL.** Managed clusters rarely use `https://kubernetes.default.svc`: GKE's issuer is
  `https://container.googleapis.com/v1/projects/<p>/locations/<l>/clusters/<c>`, EKS's an
  `oidc.eks…` URL. dir is configured with whatever `iss` the cluster's tokens carry.
- **Projection.** kube-mock writes tokens into shared volumes as the kubelet would; it can't
  show the kubelet's own timing. The harness reads those volumes the way an attacker inside a
  pod would.
- **TLS.** One private CA stands in for both the cluster CA and the public web PKI, and Caddy's
  local CA for the ingress certificate.
