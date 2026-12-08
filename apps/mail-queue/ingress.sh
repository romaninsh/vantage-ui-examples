#!/bin/sh
# Make data/mail.db from scratch: the outbox with five emails, one delivery done.
set -eu
cd "$(dirname "$0")"
mkdir -p data
rm -f data/mail.db
sqlite3 data/mail.db <<'SQL'
CREATE TABLE app_user (id TEXT PRIMARY KEY, name TEXT NOT NULL, login TEXT NOT NULL UNIQUE);
CREATE TABLE session (id TEXT PRIMARY KEY, uid TEXT REFERENCES app_user(id));
CREATE TABLE mail_queue (
  id TEXT PRIMARY KEY,
  notification_id TEXT NOT NULL,
  to_address TEXT NOT NULL,
  subject TEXT NOT NULL,
  body TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'pending',
  created_at TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  last_error TEXT
);
-- send_mail's claims. The primary key, `send_mail:<notification_id>`, keeps a
-- notification from being claimed twice.
CREATE TABLE mail_done (
  id TEXT PRIMARY KEY,
  workflow TEXT NOT NULL,
  key TEXT NOT NULL,
  claimed_at TEXT NOT NULL,
  outcome TEXT,
  error TEXT
);

INSERT INTO app_user VALUES ('1', 'Mailer', 'mailer@shop.example');

-- Ana's shipping notice is queued twice (the checkout retried); it goes out once.
-- Ben's reminder sent yesterday; Cleo's bounced five times and is parked.
INSERT INTO mail_queue (id, notification_id, to_address, subject, body, state, created_at, attempts, last_error) VALUES
 ('m1', 'n-1001', 'ana@example.com',  'Your order #1001 has shipped', 'It left the warehouse today.', 'pending', '2026-12-01T09:00:00Z', 0, NULL),
 ('m2', 'n-1001', 'ana@example.com',  'Your order #1001 has shipped', 'It left the warehouse today.', 'pending', '2026-12-01T09:00:04Z', 0, NULL),
 ('m3', 'n-1002', 'dan@example.com',  'Invoice INV-2042 is due on Friday', 'Pay by card or bank transfer.', 'pending', '2026-12-01T09:05:00Z', 0, NULL),
 ('m4', 'n-0999', 'ben@example.com',  'Your basket is waiting', 'Two items are still in it.', 'sent', '2026-11-30T17:00:00Z', 0, NULL),
 ('m5', 'n-0998', 'cleo@old-isp.example', 'Your order #0998 has shipped', 'It left the warehouse today.', 'pending', '2026-11-30T08:00:00Z', 5, '550 5.1.1 mailbox unavailable');
INSERT INTO mail_done VALUES
 ('send_mail:n-0999', 'send_mail', 'n-0999', '2026-11-30T17:00:02Z', 'done', NULL);
SQL
echo "data/mail.db: 5 emails, 3 pending"
