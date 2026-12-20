"""Who can reach which port: DESIGN.md section 7 as compose networks plus per-network binds.
Each probe shares one service's network stack (compose.yaml, `network_mode: service:<name>`),
so it reaches exactly what that service reaches; probe-rogue is a workload nobody listed.

Allowed edges connect by name. Denied edges are tried against every address the target has,
so a denial can't pass just because a name didn't resolve."""

import pytest

from lib.cluster import reachable, unreachable_by_address

# (service, name the allowed side uses, port)
DIR_INT = ("dir", "dir.dir.svc.cluster.local", 8443)
DIR_PUB = ("dir", "dir.pub-dir", 8080)
PEAK_INT = ("peak", "peak.peak.svc.cluster.local", 9443)
PEAK_PUB = ("peak", "peak.pub-peak", 8080)
PEAK_HOOKS = ("peak", "peak.hooks", 8081)
SALES_INT = ("sales", "sales.sales.svc.cluster.local", 9443)
SALES_PUB = ("sales", "sales.pub-sales", 8080)
KUBE = ("kube-mock", "kubernetes.default.svc.cluster.local", 6443)
KUBE_HOOKS = ("kube-mock", "kube-mock.hooks", 8081)
IDP_PUB = ("idp-mock", "idp-mock.pub-idp", 8080)
IDP_BACK = ("idp-mock", "idp.egress", 8080)
IDP_HOOKS = ("idp-mock", "idp-mock.hooks", 8081)
GHA = ("gha-mock", "gha-mock.egress", 8443)
GHA_HOOKS = ("gha-mock", "gha-mock.hooks", 8081)

PUBLIC = [DIR_PUB, PEAK_PUB, SALES_PUB, IDP_PUB]
HOOKS = [PEAK_HOOKS, KUBE_HOOKS, IDP_HOOKS, GHA_HOOKS]

ALLOWED = [
    *[("probe-ingress", t) for t in PUBLIC],
    ("probe-peak", DIR_INT), ("probe-peak", SALES_INT),
    ("probe-sales", DIR_INT), ("probe-sales", PEAK_INT),
    ("probe-dir", IDP_BACK), ("probe-dir", KUBE), ("probe-dir", GHA),
]

DENIED = [
    # The ingress never reaches an internal port.
    *[("probe-ingress", t) for t in (DIR_INT, PEAK_INT, SALES_INT, KUBE)],
    # Apps: no internet, no API server, no public ports of other apps.
    *[("probe-peak", t) for t in (IDP_BACK, GHA, KUBE, SALES_PUB, DIR_PUB)],
    *[("probe-sales", t) for t in (IDP_BACK, GHA, KUBE, PEAK_PUB, DIR_PUB)],
    # A public listener isn't bound on the internal network.
    ("probe-peak", ("dir", "dir.dir.svc.cluster.local", 8080)),
    ("probe-sales", ("peak", "peak.peak.svc.cluster.local", 8080)),
    # dir's other ports are its own: the plain-http internal API behind its TLS sidecar (loopback
    # only), and anything else in its network namespace, such as a dev proxy. None of them may
    # answer peak, sales or the ingress, even by address.
    *[(probe, ("dir", "dir.dir.svc.cluster.local", port))
      for probe in ("probe-peak", "probe-sales", "probe-ingress") for port in (9000, 3128)],
    # dir calls nobody but the provider, GitHub and the API server.
    ("probe-dir", PEAK_INT), ("probe-dir", SALES_INT),
    # No service reaches any test hook: only the harness does.
    # (peak's own hooks are on its own stack, so probe-peak is skipped for those.)
    *[(probe, t) for probe in ("probe-ingress", "probe-dir", "probe-peak", "probe-sales") for t in HOOKS
      if not (probe == "probe-peak" and t is PEAK_HOOKS)],
    # A workload in a namespace nobody listed reaches nothing.
    *[("probe-rogue", t) for t in (DIR_INT, PEAK_INT, SALES_INT, KUBE, IDP_BACK, GHA, *PUBLIC, *HOOKS)],
]


def edge_id(value):
    return value[1] if isinstance(value, tuple) else value


@pytest.mark.parametrize("probe,target", ALLOWED, ids=edge_id)
def test_allowed(probe, target):
    _, host, port = target
    assert reachable(probe, host, port)


@pytest.mark.parametrize("probe,target", DENIED, ids=edge_id)
def test_denied(probe, target):
    service, _, port = target
    assert unreachable_by_address(probe, service, port)
