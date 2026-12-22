#!/usr/bin/env sh
# Dev only: dir on the host, with the environment compose.yaml gives the container. Its
# container (compose.dev.yaml) forwards the public listener to :18080 and the internal one
# (TLS, served here) to :18443; dir's own outbound calls go through dir-egress.
#   VANTAGE_SERVER=~/Work/vantage-server/target/debug/vantage-server ./scripts/dev-dir.sh
set -eu
cd "$(dirname "$0")/.."
export ISSUER=https://dir.localtest.me
export DB="$PWD/data/dir.sqlite"
export KUBE_ISSUER=https://kubernetes.default.svc.cluster.local
export KUBE_API=https://kubernetes.default.svc.cluster.local:6443
export CLUSTER_CA="$PWD/.pki/dir/ca.crt"
export KUBE_TOKEN_FILE="$PWD/.dev/sa-dir/kube-token"
export UPSTREAM_ISSUER=https://idp.localtest.me UPSTREAM_BACKCHANNEL=http://idp.egress:8080
export UPSTREAM_CLIENT_ID=dir SECRET_UPSTREAM_CLIENT_SECRET=dir-mock-secret   # mock only (compose.yaml)
export HTTPS_PROXY=http://127.0.0.1:13128 HTTP_PROXY=http://127.0.0.1:13128 NO_PROXY=127.0.0.1,localhost
export VANTAGE_PROJECT="$PWD/services/dir" VANTAGE_PROFILE=compose
export VANTAGE_API=public=127.0.0.1:18080,internal=127.0.0.1:18443
export VANTAGE_TLS="internal=$PWD/.pki/dir/dir.crt:$PWD/.pki/dir/dir.key"
# Stop it with `kill "$(cat .dev/dir.pid)"`, never by port: Colima's tunnel holds the other
# end of the forwarded connections, and killing it takes Docker down.
mkdir -p .dev
echo $$ > .dev/dir.pid
exec "${VANTAGE_SERVER:-vantage-server}"
