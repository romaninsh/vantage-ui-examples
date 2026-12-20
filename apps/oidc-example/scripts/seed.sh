#!/usr/bin/env sh
# Build one SQLite database per service from seeds/<service>/{schema,seed}.sql into data/.
# Each service mounts only its own file (compose.yaml). Re-running starts every database fresh.
set -eu
cd "$(dirname "$0")/.."
mkdir -p data
for dir in seeds/*/; do
  svc=$(basename "$dir")
  db="data/$svc.sqlite"
  rm -f "$db"
  sqlite3 -bail "$db" "PRAGMA foreign_keys = ON;" ".read $dir/schema.sql" ".read $dir/seed.sql" "PRAGMA foreign_key_check;"
  echo "$db"
done
