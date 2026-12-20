INSERT INTO person (id, email, name, active) VALUES
  ('p-romans', 'romans@example.org', 'Romans', 1),
  ('p-denis',  'denis@example.org',  'Denis',  1),
  ('p-peter',  'peter@example.org',  'Peter',  1),
  ('p-anna',   'anna@example.org',   'Anna',   1),
  ('p-olga',   'olga@example.org',   'Olga',   0),   -- switched off: has roles, may not sign in
  ('p-ivan',   'ivan@example.org',   'Ivan',   1),   -- the provider hasn't verified his address
  ('p-mia',    'mia@example.org',    'Mia',    1);   -- signs in only in the binding tests: two provider accounts share her address

INSERT INTO app (id, namespace, service_account, redirect_uri, post_logout_redirect_uri) VALUES
  ('dir',      'dir',   'dir',   NULL, NULL),
  ('peak',     'peak',  'peak',  'https://peak.localtest.me/callback',  'https://peak.localtest.me/signed-out'),
  ('sales',    'sales', 'sales', 'https://sales.localtest.me/callback', 'https://sales.localtest.me/signed-out'),
  ('ingestor', NULL,    NULL,    NULL, NULL);   -- no pod: admitted only through federation_rule

INSERT INTO role (id, person_id, app_id, role) VALUES
  ('p-romans:dir',   'p-romans', 'dir',   'admin'),
  ('p-romans:peak',  'p-romans', 'peak',  'admin'),
  ('p-romans:sales', 'p-romans', 'sales', 'admin'),
  ('p-denis:peak',   'p-denis',  'peak',  'viewer'),
  ('p-denis:sales',  'p-denis',  'sales', 'salesperson'),
  ('p-peter:peak',   'p-peter',  'peak',  'viewer'),
  ('p-peter:sales',  'p-peter',  'sales', 'salesperson'),
  ('p-anna:sales',   'p-anna',   'sales', 'salesperson'),
  ('p-olga:sales',   'p-olga',   'sales', 'salesperson'),
  ('p-ivan:sales',   'p-ivan',   'sales', 'salesperson'),
  ('p-mia:sales',    'p-mia',    'sales', 'salesperson');

-- sales may list peak's lead ids as itself (rule 5).
INSERT INTO client_grant (id, client_app, target_app, scope) VALUES
  ('sales:peak:leads:read', 'sales', 'peak', 'leads:read');

-- The ingestor may add leads to peak, and nothing else (rule 9).
INSERT INTO client_grant (id, client_app, target_app, scope) VALUES
  ('ingestor:peak:leads:add', 'ingestor', 'peak', 'leads:add');

-- One workflow becomes the ingestor: the ingest job of the ingest workflow file on main of
-- acme/lead-feeds, in its `lead-ingest` environment, on a schedule or by hand, on GitHub's own
-- runners. Repository and owner are pinned by numeric id, so a renamed, deleted-and-recreated
-- or forked repository with the same name doesn't match. `job_workflow_ref` is the file the
-- job's steps come from: pinning it refuses a job that calls in a reusable workflow.
INSERT INTO federation_rule (id, app_id, issuer, audience, claims, max_age) VALUES
  ('gha-lead-feeds', 'ingestor', 'https://gha-mock.egress:8443', 'https://dir.localtest.me',
   '{"repository": "acme/lead-feeds",
     "repository_id": "880001",
     "repository_owner_id": "770001",
     "ref": "refs/heads/main",
     "workflow_ref": "acme/lead-feeds/.github/workflows/ingest.yaml@refs/heads/main",
     "job_workflow_ref": "acme/lead-feeds/.github/workflows/ingest.yaml@refs/heads/main",
     "environment": "lead-ingest",
     "event_name": ["schedule", "workflow_dispatch"],
     "runner_environment": "github-hosted"}',
   600);

-- peak may ask sales for contacts on behalf of a viewer signed in to peak (rule 6).
INSERT INTO delegation_grant (id, actor_app, target_app, scope) VALUES ('peak-sales-contacts', 'peak', 'sales', 'contacts:read');
