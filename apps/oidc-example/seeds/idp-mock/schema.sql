-- The external identity provider (stands in for Google). Outside the cluster.
-- It proves who a person is and nothing else: it knows no apps and no roles.

CREATE TABLE account (
  sub            TEXT PRIMARY KEY,          -- stable, never reused (Google's numeric id)
  email          TEXT NOT NULL,             -- not unique: providers let an address move between accounts
  email_verified INTEGER NOT NULL CHECK (email_verified IN (0, 1)),
  name           TEXT NOT NULL
);

-- Relying parties registered at the provider. Only dir is one.
CREATE TABLE client (
  client_id          TEXT PRIMARY KEY,
  client_secret_hash TEXT NOT NULL,         -- sha256 hex; client_secret_basic, as Google uses
  redirect_uri       TEXT NOT NULL          -- exact match, no wildcards
);

-- One-time authorization codes (RFC 6749 4.1, PKCE RFC 7636).
CREATE TABLE auth_code (
  code           TEXT PRIMARY KEY,
  client_id      TEXT NOT NULL REFERENCES client(client_id),
  sub            TEXT NOT NULL REFERENCES account(sub),
  redirect_uri   TEXT NOT NULL,
  code_challenge TEXT NOT NULL,             -- S256 only
  nonce          TEXT,
  expires_at     INTEGER NOT NULL,
  used_at        INTEGER                    -- set on first redemption; a second one fails
);
