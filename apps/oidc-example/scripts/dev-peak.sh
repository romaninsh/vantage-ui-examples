#!/usr/bin/env sh
# Dev only: peak on the host, with the environment compose.yaml gives the container. Its
# container (compose.dev.yaml) forwards the public listener to :18081, the internal one
# (TLS, served here) to :18444 and the test hooks to :18082; peak's own outbound
# calls (dir and sales internal ports) go through peak-egress.
#   VANTAGE_SERVER=~/Work/vantage-server/target/debug/vantage-server ./scripts/dev-peak.sh
set -eu
cd "$(dirname "$0")/.."
export APP_ID=peak PUBLIC_URL=https://peak.localtest.me
export DB="$PWD/data/peak.sqlite"
export SESSION_IDLE_SECONDS=900
export DIR_ISSUER=https://dir.localtest.me
export DIR_METADATA=https://dir.dir.svc.cluster.local:8443/.well-known/openid-configuration
export DIR_INTERNAL=https://dir.dir.svc.cluster.local:8443
export SALES_INTERNAL=https://sales.sales.svc.cluster.local:9443
export SA_TOKEN_FILE="$PWD/.dev/sa-peak/dir-token"
export CLUSTER_CA="$PWD/.pki/peak/ca.crt"
export HTTPS_PROXY=http://127.0.0.1:13129 HTTP_PROXY=http://127.0.0.1:13129 NO_PROXY=127.0.0.1,localhost
export VANTAGE_PROJECT="$PWD/services/peak" VANTAGE_PROFILE=compose
export VANTAGE_API=public=127.0.0.1:18081,internal=127.0.0.1:18444,hooks=127.0.0.1:18082
export VANTAGE_TLS="internal=$PWD/.pki/peak/peak.crt:$PWD/.pki/peak/peak.key"
# Stop it with `kill "$(cat .dev/peak.pid)"`, never by port (see dev-dir.sh).
mkdir -p .dev
echo $$ > .dev/peak.pid
exec "${VANTAGE_SERVER:-vantage-server}"
