# gha-mock: GitHub Actions' OIDC token issuer

Stands in for `https://token.actions.githubusercontent.com`, outside the cluster. A workflow run
asks GitHub for an OIDC token with an audience of its choosing; the token's claims say exactly
which repository, branch, workflow, event and runner it is. Nothing is stored: no database.

Not implemented yet. Issuer `https://gha-mock.egress:8443` (certificate from `scripts/pki.sh`).

## Public (dir reaches it on the `egress` network)

| Endpoint | Behaviour |
|---|---|
| `GET /.well-known/openid-configuration` | `issuer`, `jwks_uri`, `id_token_signing_alg_values_supported: [RS256]`, `claims_supported` |
| `GET /.well-known/jwks` | Public keys, with `kid` |

## Token (RS256 JWT, GitHub's format)

```json
{
  "iss": "https://gha-mock.egress:8443",
  "aud": "https://dir.localtest.me",
  "sub": "repo:acme/lead-feeds:environment:lead-ingest",
  "environment": "lead-ingest",
  "repository": "acme/lead-feeds", "repository_id": "880001",
  "repository_owner": "acme", "repository_owner_id": "770001",
  "ref": "refs/heads/main", "ref_type": "branch", "sha": "<40 hex>",
  "workflow": "ingest", "workflow_ref": "acme/lead-feeds/.github/workflows/ingest.yaml@refs/heads/main",
  "job_workflow_ref": "acme/lead-feeds/.github/workflows/ingest.yaml@refs/heads/main",
  "event_name": "schedule", "runner_environment": "github-hosted",
  "run_id": "…", "run_attempt": "1", "actor": "github-actions[bot]",
  "jti": "<uuid>", "iat": 1797000000, "nbf": 1797000000, "exp": 1797000300
}
```

A job that names an environment gets `environment` and the `sub` above; without one, `sub` is
`repo:<repo>:ref:<ref>` and there is no `environment` claim. `job_workflow_ref` differs from
`workflow_ref` when the job runs a reusable workflow from another file.

## Test hooks (the harness only, `http://gha-mock.hooks:8081`)

The harness plays the workflow run: it asks for the token a run would get.

| Endpoint | Behaviour |
|---|---|
| `POST /_test/tokens` | `{"claims": {…}}`: the token above with these claims replaced (`null` removes one). Signed with the published key. |
| `POST /_test/forge` | The same, signed with a key that isn't published |
