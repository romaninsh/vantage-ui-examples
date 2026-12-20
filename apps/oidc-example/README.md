# oidc-example

Three services, one directory, one external sign-in, and nobody holding a copy of anybody
else's data. The design is in [docs/DESIGN.md](docs/DESIGN.md); this folder holds the cluster,
the seeds and the end-to-end tests that prove it. **The services aren't implemented yet**: each
`services/<name>/README.md` is the contract the tests are written against.

| Service | Namespace | Holds | Contract |
|---|---|---|---|
| idp-mock | outside the cluster | people's sign-in accounts (stands in for Google) | [services/idp-mock](services/idp-mock/README.md) |
| gha-mock | outside the cluster | nothing (stands in for GitHub Actions' OIDC token issuer) | [services/gha-mock](services/gha-mock/README.md) |
| kube-mock | kube-system | service accounts, pods, the cluster's token signing key | [services/kube-mock](services/kube-mock/README.md) |
| dir | dir | people, apps, roles, grants; issues and introspects every token | [services/dir](services/dir/README.md) |
| peak | peak | anonymous lead ids | [services/peak](services/peak/README.md) |
| sales | sales | names and contacts, per claim; event leads | [services/sales](services/sales/README.md) |

## The rules

1. Only people listed in dir sign in to an app, and only with a role in that app.
2. Peak holds only anonymous lead ids.
3. Sales holds contact details and names, each recorded by the salesperson who claimed the lead.
4. In sales, a salesperson sees their own leads with contacts, others' claimed leads as
   "claimed by another salesperson" (nothing else), unclaimed leads by id, and only their own
   event leads.
5. Sales lists peak's lead ids as itself, so salespeople without peak access still work them.
6. Peak viewers see every lead id, with contacts from sales only where they may see them in sales.
7. The admin sees everything.
8. Nothing keeps a copy of another component's data or decisions. Every answer is fetched fresh.
9. The lead ingestor, a GitHub Actions workflow outside the cluster, may add a lead to peak and
   do nothing else. It proves who it is with GitHub's OIDC token, which dir trades for a peak
   token only when a federation rule matches (repository and owner by id, `main`, one workflow
   file, scheduled or manual runs, GitHub's runners). Peak answers "added" and stores nothing.

## Seeded people

| Person | dir | peak | sales |
|---|---|---|---|
| Romans | admin | admin | admin |
| Denis | | viewer | salesperson: claimed L-1001, L-1002 |
| Peter | | viewer | salesperson: claimed L-1003 |
| Anna | | | salesperson: event leads E-2001, E-2002 |
| Olga | switched off | | salesperson |
| Ivan | (provider hasn't verified his address) | | salesperson |
| Mia | | | salesperson (two provider accounts share her address; the binding tests) |
| Eve | not in dir | | |

## Kubernetes, simulated

- **Namespaces and NetworkPolicy:** one compose network per allowed edge (DESIGN.md section 7),
  and every listener bound to its address on that one network. Each `probe-*` container shares
  one service's network stack, and `probe-rogue` is a workload nobody listed;
  `test_80_network.py` runs curl in them, and tries denied edges against every address the
  target has. DESIGN.md section 12 lists what this can't prove about a real cluster.
- **Service-account tokens:** kube-mock is the cluster's token issuer. It projects short-lived,
  pod-bound JWTs into each pod's volume (the kubelet's job), publishes its JWKS at the standard
  discovery path, and answers TokenReview, so dir's code would run unchanged on a real cluster.
- **Cluster TLS:** `scripts/pki.sh` is cert-manager: one CA, one serving certificate per
  internal endpoint. The ingress uses Caddy's local CA for `*.localtest.me`.
- **The harness** (`tests`) plays the browser through the ingress and, for the misuse tests, a
  workload that stole a pod's token. It reads projected tokens from the pods' volumes and calls
  the `/_test` hooks of the mocks and peak, each over a network shared by that service and the
  harness alone. It tells the provider who is signing in with the `X-Mock-Login` header.

## Standards

OIDC Core and Discovery; OAuth 2.0 authorization code with PKCE S256 (RFC 6749, 7636);
client authentication in RFC 7523's assertion framing, the assertion being the workload's
projected token (advertised as `kubernetes_service_account_jwt`, not `private_key_jwt`); token introspection (RFC 7662); revocation (RFC 7009); token exchange
(RFC 8693) for acting on a viewer's behalf and for workload identity federation (GitHub Actions
OIDC); resource indicators (RFC 8707); RP-initiated logout;
the backend-for-frontend pattern (browser holds only `__Host-` cookies); Kubernetes bound
service-account tokens and TokenReview.

## Running

```sh
./scripts/seed.sh                  # data/<service>.sqlite from seeds/
./scripts/pki.sh                   # .pki/: cluster CA and serving certificates
docker compose up -d --build       # needs the services implemented
docker compose run --rm tests      # all of tests/; add -k <name> for one area
```

| Test file | Covers |
|---|---|
| `test_00_discovery.py` | what the issuers publish |
| `test_10_sign_in.py` | the redirect chain, cookies, rule 1, account binding, login CSRF, SSO, PKCE, state, logout without tokens in URLs |
| `test_20_sales_view.py` | rules 4 and 5, per person |
| `test_30_peak_view.py` | rule 6 |
| `test_40_service_identity.py` | workload tokens: shape, rotation, every way to fake one, deleted pods (introspection too), grants, the apps after rotation |
| `test_50_delegation.py` | token exchange: what it names, what it can't do, revocation, lost roles, a disabled grant |
| `test_55_federation.py` | the ingestor: every run that mustn't match, replay, least privilege, disabling the rule |
| `test_60_introspection.py` | audience-only introspection, access tokens only, peak's internal API |
| `test_70_revocation.py` | access changes apply on the next request; refresh rotation; dir admin; switched-off people; idle sessions; new leads show at once |
| `test_80_network.py` | every allowed and denied edge, test hooks included |
| `test_90_availability.py` | a component down means missing data, never stale data |
| `test_95_data_at_rest.py` | what each database may hold |
