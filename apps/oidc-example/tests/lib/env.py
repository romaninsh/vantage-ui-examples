"""Where everything is, as the harness sees it (compose.yaml, service `tests`)."""

import os
from functools import cache

import httpx

CADDY_ROOT = os.environ.get("CADDY_ROOT", "/caddy/pki/authorities/local/root.crt")
CLUSTER_CA = os.environ.get("CLUSTER_CA", "/pki/ca.crt")
PROJECT = os.environ.get("COMPOSE_PROJECT", "oidc-example")

# Public, through the ingress.
IDP = "https://idp.localtest.me"
DIR = "https://dir.localtest.me"
APP = {"peak": "https://peak.localtest.me", "sales": "https://sales.localtest.me"}

# Internal, cluster CA.
DIR_INTERNAL = "https://dir.dir.svc.cluster.local:8443"
INTERNAL = {
    "peak": "https://peak.peak.svc.cluster.local:9443",
    "sales": "https://sales.sales.svc.cluster.local:9443",
}

# Test hooks, each on its own network shared only with the harness (compose.yaml, hooks-*).
IDP_TEST = "http://idp-mock.hooks:8081"
KUBE_TEST = "http://kube-mock.hooks:8081"
GHA_TEST = "http://gha-mock.hooks:8081"
PEAK_TEST = "http://peak.hooks:8081"

# Projected tokens, read from the pods' volumes ("stolen").
STOLEN = "/stolen/{namespace}/dir-token"

PEOPLE = {
    "romans": ("p-romans", "romans@example.org"),
    "denis": ("p-denis", "denis@example.org"),
    "peter": ("p-peter", "peter@example.org"),
    "anna": ("p-anna", "anna@example.org"),
    "olga": ("p-olga", "olga@example.org"),
    "ivan": ("p-ivan", "ivan@example.org"),
    "mia": ("p-mia", "mia@example.org"),
    "eve": (None, "eve@example.org"),
}
# Two provider accounts share Mia's address; only the binding tests sign in as either.
IDP_SUB = {"mia": "110000000000000000009", "not-mia": "110000000000000000010"}


@cache
def public_http() -> httpx.Client:
    """Through the ingress, trusting Caddy's local CA. Created on first use, inside the harness."""
    return httpx.Client(verify=CADDY_ROOT, timeout=5)


@cache
def internal_http() -> httpx.Client:
    """To internal endpoints, trusting the cluster CA (scripts/pki.sh)."""
    return httpx.Client(verify=CLUSTER_CA, timeout=5)


# Seeded data (seeds/peak, seeds/sales).
PEAK_LEADS = ["L-1001", "L-1002", "L-1003", "L-1004", "L-1005"]
CLAIMS = {"L-1001": "denis", "L-1002": "denis", "L-1003": "peter"}
EVENT_LEADS = {"E-2001": "anna", "E-2002": "anna"}
