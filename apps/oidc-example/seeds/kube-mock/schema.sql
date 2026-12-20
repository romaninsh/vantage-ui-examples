-- Stands in for the Kubernetes API server's part in workload identity:
--   * the service-account token issuer (OIDC discovery + JWKS, as /.well-known/openid-configuration
--     and /openid/v1/jwks on a real cluster),
--   * the kubelet's token projection (writes short-lived, pod-bound tokens into each pod's volume),
--   * the TokenReview API (authentication.k8s.io/v1), which also checks that the bound pod still exists.
-- The signing key is generated at start and never stored here.

CREATE TABLE service_account (
  namespace TEXT NOT NULL,
  name      TEXT NOT NULL,
  uid       TEXT NOT NULL UNIQUE,
  PRIMARY KEY (namespace, name)
);

CREATE TABLE pod (
  namespace       TEXT NOT NULL,
  name            TEXT NOT NULL,
  uid             TEXT NOT NULL UNIQUE,
  service_account TEXT NOT NULL,
  deleted_at      INTEGER,                  -- a deleted pod's tokens fail TokenReview at once
  PRIMARY KEY (namespace, name),
  FOREIGN KEY (namespace, service_account) REFERENCES service_account(namespace, name)
);

-- What the projector writes into each pod (a projected serviceAccountToken volume source).
CREATE TABLE projection (
  namespace          TEXT NOT NULL,
  pod                TEXT NOT NULL,
  path               TEXT NOT NULL,         -- file name inside the pod's token volume
  audience           TEXT NOT NULL,
  expiration_seconds INTEGER NOT NULL CHECK (expiration_seconds >= 600),
  PRIMARY KEY (namespace, pod, path),
  FOREIGN KEY (namespace, pod) REFERENCES pod(namespace, name)
);

-- RBAC, reduced to the one binding that matters: who may call TokenReview (system:auth-delegator).
CREATE TABLE auth_delegator (
  namespace       TEXT NOT NULL,
  service_account TEXT NOT NULL,
  PRIMARY KEY (namespace, service_account)
);
