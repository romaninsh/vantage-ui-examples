#!/usr/bin/env sh
# Dev only: sales on the host, with the environment compose.yaml gives the container. Its
# container (compose.dev.yaml) forwards the public listener to :18083 and the internal one
# (TLS, served here) to :18445; sales's own outbound calls (dir and peak internal
# ports) go through sales-egress.
#   VANTAGE_SERVER=~/Work/vantage-server/target/debug/vantage-server ./scripts/dev-sales.sh
set -eu
cd "$(dirname "$0")/.."
export APP_ID=sales PUBLIC_URL=https://sales.localtest.me
export DB="$PWD/data/sales.sqlite"
export SESSION_IDLE_SECONDS=900
export DIR_ISSUER=https://dir.localtest.me
export DIR_METADATA=https://dir.dir.svc.cluster.local:8443/.well-known/openid-configuration
export DIR_INTERNAL=https://dir.dir.svc.cluster.local:8443
export PEAK_INTERNAL=https://peak.peak.svc.cluster.local:9443
export SA_TOKEN_FILE="$PWD/.dev/sa-sales/dir-token"
export CLUSTER_CA="$PWD/.pki/sales/ca.crt"
export HTTPS_PROXY=http://127.0.0.1:13130 HTTP_PROXY=http://127.0.0.1:13130 NO_PROXY=127.0.0.1,localhost
export VANTAGE_PROJECT="$PWD/services/sales" VANTAGE_PROFILE=compose
export VANTAGE_API=public=127.0.0.1:18083,internal=127.0.0.1:18445
export VANTAGE_TLS="internal=$PWD/.pki/sales/sales.crt:$PWD/.pki/sales/sales.key"
# Stop it with `kill "$(cat .dev/sales.pid)"`, never by port (see dev-dir.sh).
mkdir -p .dev
echo $$ > .dev/sales.pid
exec "${VANTAGE_SERVER:-vantage-server}"
