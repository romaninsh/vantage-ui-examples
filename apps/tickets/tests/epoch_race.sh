#!/bin/sh
# tests/epoch_race.sh <compose project> <ticket id> [seconds]: stand in for a second
# editor whose save of the ticket is in flight. In one transaction it raises the
# ticket's epoch and title, then holds the row (and its lock) for a few seconds
# before committing. Run save_ticket from the old epoch during that window
# (run_data_script as a member): it must fail with "saved by someone else", and the
# title must end as "raced by the other editor".
set -eu
cd "$(dirname "$0")/.."
P="${1:?compose project}"
ID="${2:?ticket id}"
S="${3:-3}"
docker compose -p "$P" -f composer.yaml exec -T postgres psql -U postgres -q -v ON_ERROR_STOP=1 <<SQL
BEGIN;
UPDATE ticket SET epoch = epoch + 1, title = 'raced by the other editor' WHERE id = $ID;
SELECT pg_sleep($S);
COMMIT;
SQL
docker compose -p "$P" -f composer.yaml exec -T postgres psql -U postgres -tA \
  -c "SELECT 'after: epoch=' || epoch || ' title=' || title FROM ticket WHERE id = $ID"
