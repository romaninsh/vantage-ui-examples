#!/bin/sh
# Make data/auth.db and data/main.db from scratch: Ana (1) and Ben (2), password
# "flags-demo-pw" for both; Ana 300 submitted + 200 draft, Ben 600 submitted.
set -eu
cd "$(dirname "$0")"
# Tables are dropped and made again in place, so a running app or server keeps
# its connection to the same files.
mkdir -p data
HASH='$argon2id$v=19$m=19456,t=2,p=1$/NZRcRpGl/WAnk0U9DzPQg$ueVIoNXHwUysN/qIX5T2dAyl7y/lf2lW4+OCvDcErbY'
sqlite3 data/auth.db <<SQL
DROP TABLE IF EXISTS person;
CREATE TABLE person (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, login TEXT NOT NULL UNIQUE, password_hash TEXT
);
INSERT INTO person VALUES
  (1, 'Ana', 'ana', '$HASH'),
  (2, 'Ben', 'ben', '$HASH');
SQL
sqlite3 data/main.db <<'SQL'
DROP TABLE IF EXISTS expense;
CREATE TABLE expense (
  id INTEGER PRIMARY KEY,
  owner_id INTEGER NOT NULL,
  amount INTEGER NOT NULL,
  status TEXT NOT NULL,
  note TEXT
);
INSERT INTO expense VALUES
  (1, 1, 300, 'submitted', 'Ana: train tickets'),
  (2, 1, 200, 'draft',     'Ana: hotel'),
  (3, 2, 600, 'submitted', 'Ben: laptop');
SQL
echo "data/auth.db: 2 people; data/main.db: 3 expenses (team submitted 900)"
