INSERT INTO service_account (namespace, name, uid) VALUES
  ('dir',   'dir',   '5a1d0000-0000-4000-8000-000000000001'),
  ('peak',  'peak',  '5a1d0000-0000-4000-8000-000000000002'),
  ('sales', 'sales', '5a1d0000-0000-4000-8000-000000000003'),
  ('rogue', 'rogue', '5a1d0000-0000-4000-8000-000000000004');   -- a workload dir doesn't know

INSERT INTO pod (namespace, name, uid, service_account) VALUES
  ('dir',   'dir-0',   'b0d00000-0000-4000-8000-000000000001', 'dir'),
  ('peak',  'peak-0',  'b0d00000-0000-4000-8000-000000000002', 'peak'),
  ('sales', 'sales-0', 'b0d00000-0000-4000-8000-000000000003', 'sales'),
  ('rogue', 'rogue-0', 'b0d00000-0000-4000-8000-000000000004', 'rogue');

-- peak and sales authenticate to dir; dir authenticates to the API server for TokenReview.
-- rogue gets a token for dir too: proving that a valid cluster token alone opens nothing.
INSERT INTO projection (namespace, pod, path, audience, expiration_seconds) VALUES
  ('peak',  'peak-0',  'dir-token',  'dir', 600),
  ('sales', 'sales-0', 'dir-token',  'dir', 600),
  ('rogue', 'rogue-0', 'dir-token',  'dir', 600),
  ('dir',   'dir-0',   'kube-token', 'https://kubernetes.default.svc.cluster.local', 3600);

INSERT INTO auth_delegator (namespace, service_account) VALUES ('dir', 'dir');
