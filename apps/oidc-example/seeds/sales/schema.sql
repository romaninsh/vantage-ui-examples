-- sales: who a lead really is, recorded by the salesperson who claimed it (rule 3).
-- It never stores a copy of peak's lead list (rule 8): peak lead ids appear here only
-- because someone claimed them.

CREATE TABLE claim (
  lead_id    TEXT PRIMARY KEY,              -- a peak lead id
  claimed_by TEXT NOT NULL,                 -- dir person id (`sub`)
  claimed_by_name TEXT NOT NULL,            -- their name in dir when they claimed it (for the admin)
  name       TEXT NOT NULL,
  phone      TEXT,
  email      TEXT,
  claimed_at INTEGER NOT NULL
);

-- Leads a salesperson created directly, with no peak id (Anna's events).
-- Visible only to their creator and the admin.
CREATE TABLE event_lead (
  id         TEXT PRIMARY KEY,
  created_by TEXT NOT NULL,                 -- dir person id
  created_by_name TEXT NOT NULL,            -- their name in dir when they created it
  event      TEXT NOT NULL,
  name       TEXT NOT NULL,
  phone      TEXT,
  email      TEXT,
  created_at INTEGER NOT NULL
);

-- Same backend-for-frontend session as peak's.
CREATE TABLE session (
  id            TEXT PRIMARY KEY,
  access_token  TEXT NOT NULL,
  refresh_token TEXT NOT NULL,
  created_at    INTEGER NOT NULL,
  idle_expires_at INTEGER NOT NULL
);

-- Bound to the browser that started it, through `__Host-sales_login` (see seeds/peak).
CREATE TABLE login_attempt (
  state           TEXT PRIMARY KEY,
  browser_binding TEXT NOT NULL,
  nonce           TEXT NOT NULL,
  code_verifier   TEXT NOT NULL,
  return_to       TEXT NOT NULL,
  expires_at      INTEGER NOT NULL
);
