#!/bin/sh
# ingress.sh <compose project> [seed|perf]: load tests/schema.sql, and tests/seed.sql
# when asked; `perf` also adds tests/seed_perf.sql (50 more tickets) on top.
# The compose project name is in services_status (stack.compose_project).
set -eu
cd "$(dirname "$0")"
P="${1:?compose project name: services_status, stack.compose_project}"
Q() { docker compose -p "$P" -f composer.yaml exec -T postgres psql -U postgres -q -v ON_ERROR_STOP=1; }
Q < tests/schema.sql
if [ "${2:-}" = seed ] || [ "${2:-}" = perf ]; then Q < tests/seed.sql; fi
if [ "${2:-}" = perf ]; then Q < tests/seed_perf.sql; fi
echo "schema loaded${2:+, seed loaded}"
