# dir: directory, OpenID Provider, authorization server

The one place access is granted or removed, and the only issuer peak and sales trust
(`docs/DESIGN.md`, D1–D6). It is the only relying party of the external provider.

Not implemented yet. Database: `seeds/dir`.

## Public (`https://dir.localtest.me`, through the ingress)

| Endpoint | Behaviour |
|---|---|
| `GET /.well-known/openid-configuration` | `issuer`, `authorization_endpoint`, `token_endpoint` and `introspection_endpoint` and `revocation_endpoint` (the internal URLs), `jwks_uri`, `end_session_endpoint`; `code_challenge_methods_supported: [S256]`; `grant_types_supported: [authorization_code, refresh_token, client_credentials, urn:ietf:params:oauth:grant-type:token-exchange]`; `token_endpoint_auth_methods_supported: [kubernetes_service_account_jwt]` (see "Client authentication" below; deliberately not `private_key_jwt`) |
| `GET /jwks` | Keys for dir's ID tokens (RS256). Access tokens are opaque and never signed. |
| `GET /authorize` | Code flow with PKCE S256, `state`, `nonce`. Validates `client_id` and its exact `redirect_uri` before anything else: an unknown client, a client nobody signs in to (no `redirect_uri`, such as `ingestor`) or another URI gets 400 JSON `{"error": "invalid_client"}` or `invalid_request`, never a redirect. Without a dir SSO session, it redirects to the provider. With one, it skips the provider. **Rule 1 is here:** the person must be active and hold a role in `client_id`'s app; otherwise it redirects back with `error=access_denied` and records `sign_in_refused`. |
| `GET /callback` | The provider's redirect. Checks `state` against dir's own pre-login cookie `__Host-dir_login` (as the apps do); redeems the code with PKCE on the back channel; verifies the ID token (signature by `kid`, `iss`, `aud=dir`, `exp`, `nonce`, `email_verified=true`). Finds the person by `(iss, sub)`; on a first sign-in, by verified email, and binds `(iss, sub)`. An address whose person is already bound to another `sub` is refused. Sets the SSO cookie `__Host-dir_sso` (`Secure`, `HttpOnly`, `SameSite=Lax`, path `/`). |
| `GET /logout` | RP-initiated logout 1.0 **without `id_token_hint`**, so no token passes through the browser: `client_id`, `post_logout_redirect_uri` (that client's registered one, exactly), `state`. A request carrying `id_token_hint` is refused (400 JSON), so no app can leak one into a URL. With an SSO session: 200 JSON `{"logout": {"csrf", "client_id", "post_logout_redirect_uri", "state"}}`, a confirmation the frontend posts back (the spec asks the OP to confirm a logout it can't tie to a token; this also stops logout CSRF). Without one: 303 to `post_logout_redirect_uri?state=…`. |
| `POST /logout` | JSON: the `logout` object from the confirmation, with `csrf` bound to the SSO session, and `Origin: https://dir.localtest.me`. Ends the SSO session, revokes every token issued under it in every app, clears the cookie, records `sign_out`, and answers 303 to `post_logout_redirect_uri?state=…`. |
| `GET /admin/people` | Needs a dir SSO session whose person has `admin` in app `dir`. Lists people with their roles. |
| `PUT /admin/roles/{person}/{app}` | `{"role": "..."}`. Same auth, plus `Origin: https://dir.localtest.me` (CSRF). Records `role_set`. |
| `DELETE /admin/roles/{person}/{app}` | Same auth. Records `role_removed`. Takes effect on the next introspection. |
| `PUT /admin/people/{person}` | Same auth. `{"active": true\|false}`. Switching a person off makes every token whose `sub` is that person inactive at once, ends their SSO sessions, and refuses their sign-ins. Records `person_switched_off` / `person_switched_on`. |
| `PUT /admin/delegation-grants/{id}` | Same auth. `{"enabled": true\|false}`. Disabling refuses new exchanges under the grant and makes the tokens already exchanged under it inactive at once. |
| `PUT /admin/federation-rules/{id}` | Same auth. `{"enabled": true\|false}`. Disabling a rule refuses new exchanges and makes its live tokens inactive at once. |
| `POST /federation/token` | Workload identity federation for callers outside the cluster (DESIGN.md section 11). See below. |
| `GET /healthz` | 200 |

### `POST /federation/token`

RFC 8693: `grant_type=urn:ietf:params:oauth:grant-type:token-exchange`,
`subject_token=<the platform's OIDC JWT>`,
`subject_token_type=urn:ietf:params:oauth:token-type:jwt`, `audience`, `scope`. No client
authentication: the subject token is the credential. Any other `grant_type` here is
`unsupported_grant_type`.

1. **Rate limit first.** At most `FEDERATION_RATE_LIMIT` requests per source address
   (compose: 120 a minute). Over it: 429 with `Retry-After`, before any other work.
2. **Match the issuer before fetching anything.** dir reads `iss` from the unverified token
   and looks for an enabled `federation_rule` with exactly that issuer. No rule: `invalid_grant`,
   and nothing is fetched, so a caller can't make dir connect to an address of its choosing.
3. **Keys.** dir fetches that issuer's discovery document and JWKS over `egress`. It may keep
   them (key material, not another component's decision: DESIGN.md section 8) and refetches
   on an unknown `kid`, at most once a minute per issuer.
4. **Checks.** Signature (RS256 only, by `kid`); `aud` = the rule's audience; `exp`, `nbf`;
   `iat` within `max_age`; every claim in the rule exactly (a list means one of); `jti` unseen
   (kept until `exp`). The requested `audience` and `scope` must be within the rule app's
   `client_grant`.
5. **Answer.** An opaque access token: `client_id=<rule's app>`, no `sub`, `aud` and `scope` as
   granted, 5 min, **no refresh token**.

Refusals: `invalid_grant` (any check on the subject token), `invalid_target`, `invalid_scope`;
each is recorded with the rule id and the failing claim, never the token.

A GitHub token is single-use here, so a step that retries after a network error must ask
GitHub for a new token (each request to `ACTIONS_ID_TOKEN_REQUEST_URL` gives a new `jti`),
not resend the old one.

## Internal (`https://dir.dir.svc.cluster.local:8443`, cluster CA; peak and sales only)

`GET /.well-known/openid-configuration` and `GET /jwks` are served here too, so peak and sales
(which can't reach the ingress) verify ID tokens without leaving the cluster. The document is
the public one with `jwks_uri` pointing here; `issuer` is still `https://dir.localtest.me`, and
the apps are configured with both (`DIR_ISSUER`, `DIR_METADATA`), as OIDC client libraries
allow when metadata is fetched from a private address.

### Client authentication

Every other call authenticates the calling app with `client_id` plus
`client_assertion_type=urn:ietf:params:oauth:client-assertion-type:jwt-bearer` and
`client_assertion=<the pod's projected token>`. That is RFC 7523's request framing (section
2.2), as workload identity federation in the big clouds uses it, but not RFC 7523's
`private_key_jwt` profile: the assertion's `iss` is the cluster and its `sub` is
`system:serviceaccount:<ns>:<sa>`, not the client id. dir advertises it under its own name,
`kubernetes_service_account_jwt`.

On **every** call (token, introspection, revocation), dir verifies the assertion against the
cluster JWKS, requires `aud` to contain `dir`, calls TokenReview (so a deleted pod's token
stops working at once, everywhere), and maps `system:serviceaccount:<ns>:<sa>` to the app whose
`id` is `client_id`. An app with no workload (`ingestor`) can never authenticate here. A static
`client_secret` is always refused.

| Endpoint | Behaviour |
|---|---|
| `POST /token` `authorization_code` | Code, `redirect_uri`, `code_verifier`. Single-use, 60 s, bound to the client. Returns an ID token (JWT, `aud=<app>`, `sub=<person id>`, `nonce`), an opaque access token (`aud=<app>`, 15 min) and a refresh token. A reused code revokes everything issued from it. Re-checks rule 1. |
| `POST /token` `refresh_token` | Rotates: the old refresh token dies; reusing it revokes the family. Re-checks rule 1. |

**Single use under concurrency.** A code, a refresh token and a federated `jti` are each
claimed atomically: one write that succeeds only if nobody used it yet (a conditional update, or
check and write in one transaction). Of several uses arriving at once, exactly one wins; the
rest count as reuse, with the revocation that brings. Reading a "used" flag and writing it in
two steps lets two concurrent requests both win. dir reads and sets `used_at` inside one
`atomic` block; of two such transactions the database lets one commit.
| `POST /token` `client_credentials` | `audience`, `scope`. Only within `client_grant`. Opaque, 5 min, no `sub`. |
| `POST /token` token exchange (RFC 8693) | `subject_token` (an access token **issued to this client**), `subject_token_type=urn:ietf:params:oauth:token-type:access_token`, `audience`, `scope`. Only within an enabled `delegation_grant`, only if the subject is still active, still holds a role in the client's app and holds one in the audience app. Returns an opaque token, 60 s, `sub=<person>`, `act={"client_id": "<actor>"}`, `parent` = the subject token. `issued_token_type=urn:ietf:params:oauth:token-type:access_token`. Refusals: `invalid_grant` or `unauthorized_client`, recorded. |
| `POST /introspect` (RFC 7662) | `token`. The caller must be the token's audience; otherwise `{"active": false}`. Only access tokens are introspectable: a refresh token or an authorization code is `{"active": false}`. Active tokens return `active`, `sub`, `name` (with `sub`), `client_id`, `aud`, `scope`, `exp`, `act` (exchanged tokens), and `roles`: the subject's roles **in the caller's app, computed now**. Inactive: expired, revoked, a person switched off, a parent or SSO session ended, a disabled delegation grant or federation rule. |
| `POST /revoke` (RFC 7009) | Revokes a token the caller holds, and its children. Apps call it with their refresh token on sign-out. |
