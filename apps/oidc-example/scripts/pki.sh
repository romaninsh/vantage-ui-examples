#!/usr/bin/env sh
# The cluster CA and one serving certificate per internal endpoint, into .pki/ (git-ignored).
# Stands in for cert-manager. Each service mounts only its own folder plus the CA certificate;
# the CA key stays in .pki/ca-key and is mounted nowhere.
set -eu
cd "$(dirname "$0")/.."
umask 077
rm -rf .pki && mkdir -p .pki/ca-key .pki/ca

openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 \
  -subj "/CN=oidc-example cluster CA" -keyout .pki/ca-key/ca.key -out .pki/ca/ca.crt 2>/dev/null

# service  dns name of its internal endpoint
while read -r svc dns; do
  mkdir -p ".pki/$svc"
  openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj "/CN=$dns" \
    -keyout ".pki/$svc/$svc.key" -out ".pki/$svc/$svc.csr" 2>/dev/null
  printf 'subjectAltName=DNS:%s\nextendedKeyUsage=serverAuth\n' "$dns" > ".pki/$svc/ext"
  openssl x509 -req -in ".pki/$svc/$svc.csr" -CA .pki/ca/ca.crt -CAkey .pki/ca-key/ca.key \
    -CAcreateserial -days 30 -extfile ".pki/$svc/ext" -out ".pki/$svc/$svc.crt" 2>/dev/null
  cp .pki/ca/ca.crt ".pki/$svc/ca.crt"
  rm ".pki/$svc/$svc.csr" ".pki/$svc/ext"
  echo ".pki/$svc"
done <<EOF
kube-mock kubernetes.default.svc.cluster.local
dir dir.dir.svc.cluster.local
peak peak.peak.svc.cluster.local
sales sales.sales.svc.cluster.local
gha-mock gha-mock.egress
EOF
# Containers run as 65532 and mount these read-only.
chmod -R go+rX .pki/ca .pki/kube-mock .pki/dir .pki/peak .pki/sales .pki/gha-mock
