# kube-mock: workload identity, as Kubernetes provides it

Docker compose has no API server and no kubelet. This service plays the three parts of them
that workload identity needs, with the same wire formats, so dir's code would run unchanged
against a real cluster:

1. **The service-account token issuer.** OIDC discovery at
   `/.well-known/openid-configuration` and keys at `/openid/v1/jwks`, as the API server serves
   them (service account issuer discovery).
2. **The kubelet's token projection.** For each row in `projection`, it writes a token to
   `/projected/<namespace>/<pod>/<path>` (a named volume the pod mounts read-only at
   `/var/run/secrets/tokens`). It rewrites the file at 80 % of the lifetime or every 24 h,
   whichever comes first, as the kubelet does. Writes are atomic (temp file plus rename).
3. **The TokenReview API.** `POST /apis/authentication.k8s.io/v1/tokenreviews`.

Not implemented yet. Database: `seeds/kube-mock`.

## Projected token (RS256 JWT, the real format)

```json
{
  "iss": "https://kubernetes.default.svc.cluster.local",
  "sub": "system:serviceaccount:peak:peak",
  "aud": ["dir"],
  "iat": 1797000000, "nbf": 1797000000, "exp": 1797000600,
  "jti": "<uuid>",
  "kubernetes.io": {
    "namespace": "peak",
    "serviceaccount": {"name": "peak", "uid": "<sa uid>"},
    "pod": {"name": "peak-0", "uid": "<pod uid>"}
  }
}
```

## API (`https://kubernetes.default.svc.cluster.local:6443`, cluster CA, only dir's network)

| Endpoint | Behaviour |
|---|---|
| `GET /.well-known/openid-configuration`, `GET /openid/v1/jwks` | Public; no auth |
| `POST /apis/authentication.k8s.io/v1/tokenreviews` | Caller authenticates with its own projected token (`Authorization: Bearer`, audience = the API server) and must be in `auth_delegator`; otherwise 403. Body: a `TokenReview` with `spec.token` and `spec.audiences`. `status.authenticated` is true only if the signature, `exp`, `nbf` and audience are valid **and the bound pod and service account still exist with the same uids**. On success, `status.user.username` = `system:serviceaccount:<ns>:<sa>`, `status.user.extra["authentication.kubernetes.io/pod-name"]` and `pod-uid`, and `status.audiences`. |

## Test hooks (the harness only, `http://kube-mock.hooks:8081`)

| Endpoint | Behaviour |
|---|---|
| `POST /_test/tokens` | Mint a token now: `{namespace, service_account, pod, audience, expiration_seconds, iat?}` (an `iat` in the past makes an expired one). Signed with the real key. |
| `POST /_test/forge` | The same claims, signed with a key that isn't in the JWKS |
| `DELETE /_test/pods/{namespace}/{name}` | Delete a pod: its tokens stop passing TokenReview |
| `POST /_test/pods/{namespace}/{name}` | Recreate it, **with a new uid** (old tokens stay dead) and project fresh tokens |
| `POST /_test/rotate/{namespace}/{name}` | Rewrite that pod's projected tokens now |
| `POST /_test/reset` | Back to the seed: every pod exists with its seeded uid, and every projection is rewritten now with a fresh token for that uid, into the volumes the running containers mount. A token projected before the reset for a deleted pod stays dead. |
