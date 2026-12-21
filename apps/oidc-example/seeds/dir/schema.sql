-- dir: the directory, the cluster's OpenID Provider and OAuth authorization server
-- (docs/DESIGN.md D1-D6). The one place where access is granted or removed.
-- Signing keys are generated at start and never stored here.

CREATE TABLE person (
  id       TEXT PRIMARY KEY,                -- `sub` in every token dir issues; never the email
  email    TEXT NOT NULL UNIQUE,            -- used only to bind the first sign-in
  name     TEXT NOT NULL,
  idp_iss  TEXT,                            -- bound on first sign-in...
  idp_sub  TEXT,                            -- ...and matched on (iss, sub) from then on
  active   INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
  UNIQUE (idp_iss, idp_sub)
);

-- Apps are OAuth clients and workloads at once: a client is authenticated by its pod's
-- service-account token (RFC 7523 client assertion), never by a static secret.
CREATE TABLE app (
  id              TEXT PRIMARY KEY,         -- client_id and audience
  namespace       TEXT,                     -- the workload: system:serviceaccount:<namespace>:<service_account>
  service_account TEXT,
  redirect_uri    TEXT,                     -- exact match; NULL for apps nobody signs in to
  post_logout_redirect_uri TEXT,            -- exact match (RP-initiated logout)
  UNIQUE (namespace, service_account)
);

CREATE TABLE role (
  id        TEXT PRIMARY KEY,               -- '<person_id>:<app_id>'
  person_id TEXT NOT NULL REFERENCES person(id),
  app_id    TEXT NOT NULL REFERENCES app(id),
  role      TEXT NOT NULL,
  UNIQUE (person_id, app_id),               -- one role per person per app
  CHECK (id = person_id || ':' || app_id)
);

-- An app may call another app as itself (client credentials).
CREATE TABLE client_grant (
  id         TEXT PRIMARY KEY,              -- '<client_app>:<target_app>:<scope>'
  client_app TEXT NOT NULL REFERENCES app(id),
  target_app TEXT NOT NULL REFERENCES app(id),
  scope      TEXT NOT NULL,
  UNIQUE (client_app, target_app, scope),
  CHECK (id = client_app || ':' || target_app || ':' || scope)
);

-- An app may act toward another app on behalf of a person signed in to it (RFC 8693 token exchange).
-- Disabling a grant refuses new exchanges and makes the tokens exchanged under it inactive.
CREATE TABLE delegation_grant (
  id         TEXT PRIMARY KEY,
  actor_app  TEXT NOT NULL REFERENCES app(id),
  target_app TEXT NOT NULL REFERENCES app(id),
  scope      TEXT NOT NULL,
  enabled    INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
  UNIQUE (actor_app, target_app, scope)
);

-- External workloads with no pod (a GitHub Actions workflow), admitted by the OIDC token their
-- platform gives them. A rule maps an issuer plus exact claim values to one app principal.
CREATE TABLE federation_rule (
  id         TEXT PRIMARY KEY,
  app_id     TEXT NOT NULL REFERENCES app(id),  -- the principal the caller becomes (e.g. ingestor)
  issuer     TEXT NOT NULL,                     -- exact `iss`; keys from its discovery document
  audience   TEXT NOT NULL,                     -- the `aud` the workflow must request
  claims     TEXT NOT NULL,                     -- JSON: claim -> exact value, or list of allowed values
  max_age    INTEGER NOT NULL DEFAULT 600,      -- seconds since `iat`
  enabled    INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1))
);

-- Federated tokens are single-use at dir: their `jti` is kept until they expire.
CREATE TABLE federation_jti (
  id         TEXT PRIMARY KEY,              -- '<issuer> <jti>' (an issuer is a URL, so no spaces)
  issuer     TEXT NOT NULL,
  jti        TEXT NOT NULL,
  expires_at INTEGER NOT NULL,
  UNIQUE (issuer, jti),
  CHECK (id = issuer || ' ' || jti)
);

-- Every token dir issues is opaque and lives here; introspection (RFC 7662) reads it, and
-- computes roles from `role` at that moment. Only the hash of a token is stored.
CREATE TABLE token (
  hash        TEXT PRIMARY KEY,             -- sha256 of the token value
  kind        TEXT NOT NULL CHECK (kind IN ('access', 'refresh', 'code')),
  sub         TEXT REFERENCES person(id),   -- NULL for client-credentials tokens
  client_id   TEXT NOT NULL REFERENCES app(id),
  aud         TEXT NOT NULL REFERENCES app(id),
  act         TEXT REFERENCES app(id),      -- the acting app, for exchanged tokens
  scope       TEXT NOT NULL,
  parent      TEXT REFERENCES token(hash),  -- subject token of an exchange; revoking it revokes this
  rule        TEXT REFERENCES federation_rule(id),  -- federated tokens: disabling the rule ends them
  sso_session TEXT REFERENCES sso_session(id),
  code_challenge TEXT,                      -- codes only (PKCE S256)
  redirect_uri   TEXT,                      -- codes only
  nonce          TEXT,                      -- codes only
  issued_at   INTEGER NOT NULL,
  expires_at  INTEGER NOT NULL,
  used_at     INTEGER,                      -- codes and rotated refresh tokens: one use, claimed
                                            -- by a check and write in one transaction
  revoked_at  INTEGER
);

-- dir's own sign-in session (single sign-on across apps). Ending it ends every token issued under it.
CREATE TABLE sso_session (
  id         TEXT PRIMARY KEY,              -- the cookie holds a random value; this is its hash
  person_id  TEXT NOT NULL REFERENCES person(id),
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  ended_at   INTEGER
);

-- Who changed access, and every refusal that matters.
CREATE TABLE audit_event (
  id     INTEGER PRIMARY KEY AUTOINCREMENT,
  at     INTEGER NOT NULL,
  actor  TEXT NOT NULL,                     -- person id or app id
  action TEXT NOT NULL,                     -- sign_in, sign_in_refused, role_set, role_removed, exchange, exchange_refused, ...
  detail TEXT NOT NULL                      -- JSON
);
