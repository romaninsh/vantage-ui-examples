#!/bin/sh
# Each listener binds the address its name resolves to on the one network it serves
# (compose.yaml); the internal one is TLS with the certificate cert-manager renews in place.
set -eu
exec vantage-server --api "public=$PUBLIC_BIND,internal=$INTERNAL_BIND" \
  --tls "internal=$TLS_CERT:$TLS_KEY" "$@"
