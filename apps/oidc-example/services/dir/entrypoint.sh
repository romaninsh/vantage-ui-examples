#!/bin/sh
# PUBLIC_BIND is host:port on the one network that listener serves (compose.yaml);
# vantage-server takes an address, so resolve the name first.
set -eu
host=${PUBLIC_BIND%:*}
port=${PUBLIC_BIND##*:}
addr=$(getent hosts "$host" | awk '{print $1; exit}')
exec vantage-server --host "$addr" --port "$port" "$@"
