# idp-mock: the external identity provider

Stands in for Google. A standard OpenID Provider (OIDC Core 1.0, Discovery 1.0) with one
relying party, dir. It proves who a person is and nothing else.

Not implemented yet. Database: `seeds/idp-mock`.

## Public (through the ingress, `https://idp.localtest.me`)

| Endpoint | Behaviour |
|---|---|
| `GET /.well-known/openid-configuration` | Discovery. `issuer`, `authorization_endpoint`, `token_endpoint`, `jwks_uri`, `userinfo_endpoint`; `code_challenge_methods_supported: [S256]`; `id_token_signing_alg_values_supported: [RS256]`; `token_endpoint_auth_methods_supported: [client_secret_basic]` |
| `GET /jwks` | Public signing keys, with `kid` |
| `GET /authorize` | Authorization code flow only. Requires `response_type=code`, a registered `client_id` with its exact `redirect_uri`, `scope` containing `openid`, `state`, `nonce` and `code_challenge` (S256). Errors before the redirect URI is validated answer 400 JSON; after, they redirect with `error=`. **Mock-only:** there is no login screen. The request header `X-Mock-Login` names the person at the keyboard: `<email>` picks the account with that address and the lowest `sub` (so the choice never depends on what ran before), `sub:<sub>` picks one account exactly. The provider authenticates it at once. Without the header: 400 `login_required`. Only the browser talks to this endpoint, so neither the apps nor dir carry anything about who is signing in. |

## Back channel (only dir reaches it, `http://idp.egress:8080`)

| Endpoint | Behaviour |
|---|---|
| `POST /token` | `client_secret_basic`. `grant_type=authorization_code`, the code, `redirect_uri`, `code_verifier`. Codes are single-use and last 60 s. Returns an `id_token` (RS256; `iss`, `aud=dir`, `sub`, `email`, `email_verified`, `name`, `nonce`, `iat`, `exp` 5 min) and an access token for `/userinfo`. |
| `GET /jwks`, `GET /.well-known/openid-configuration` | As above |

## Test hooks (the harness only, `http://idp-mock.hooks:8081`)

| Endpoint | Behaviour |
|---|---|
| `POST /_test/accounts/{sub}` | Change an account's `email` or `email_verified` (an address moving between accounts) |
| `POST /_test/reset` | Back to the seed |
