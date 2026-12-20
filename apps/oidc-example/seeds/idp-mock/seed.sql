INSERT INTO account (sub, email, email_verified, name) VALUES
  ('110000000000000000001', 'romans@example.org', 1, 'Romans'),
  ('110000000000000000002', 'denis@example.org',  1, 'Denis'),
  ('110000000000000000003', 'peter@example.org',  1, 'Peter'),
  ('110000000000000000004', 'anna@example.org',   1, 'Anna'),
  ('110000000000000000005', 'olga@example.org',   1, 'Olga'),        -- in dir, switched off
  ('110000000000000000006', 'eve@example.org',    1, 'Eve'),         -- not in dir at all
  ('110000000000000000007', 'ivan@example.org',   0, 'Ivan'),        -- in dir, address not verified
  ('110000000000000000008', 'romans@example.org', 1, 'Not Romans'),  -- another account claiming Romans's address
  ('110000000000000000009', 'mia@example.org',    1, 'Mia'),         -- the binding tests: Mia's account...
  ('110000000000000000010', 'mia@example.org',    1, 'Not Mia');     -- ...and another one with her address

-- dir's registration. The secret is mock-only and lives in compose.yaml: "dir-mock-secret".
INSERT INTO client (client_id, client_secret_hash, redirect_uri) VALUES
  ('dir', '36f91ed6bfb3bad5de65e1024f6cf0c0324595735f629dab9cd0e2c57124f21e', 'https://dir.localtest.me/callback');
