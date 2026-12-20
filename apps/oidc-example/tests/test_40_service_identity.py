"""How a workload proves which app it is: its projected service-account token as an RFC 7523
client assertion, checked against the cluster issuer and TokenReview (DESIGN.md D4, section 4)."""

import time

import pytest

from lib import kube, oauth
from lib.browser import signed_in


def test_the_projected_token_has_the_kubernetes_shape():
    claims = kube.claims(oauth.stolen("sales"))
    assert claims["iss"] == "https://kubernetes.default.svc.cluster.local"
    assert claims["sub"] == "system:serviceaccount:sales:sales"
    assert claims["aud"] == ["dir"]
    assert 600 <= claims["exp"] - claims["iat"] <= 3600
    k8s = claims["kubernetes.io"]
    assert k8s["namespace"] == "sales" and k8s["serviceaccount"]["name"] == "sales"
    assert k8s["pod"]["name"] == "sales-0" and k8s["pod"]["uid"]


def test_the_projected_token_rotates():
    before = oauth.stolen("sales")
    kube.rotate("sales", "sales-0")
    assert oauth.stolen("sales") != before
    assert oauth.client_credentials("sales", "peak", "leads:read").status_code == 200


def test_a_known_workload_gets_a_client_credentials_token():
    r = oauth.client_credentials("sales", "peak", "leads:read")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["token_type"].lower() == "bearer"
    assert body["expires_in"] <= 300
    assert body["access_token"].count(".") != 2, "access tokens are opaque, not JWTs"
    assert "refresh_token" not in body
    assert "no-store" in r.headers["cache-control"]


def refused(r):
    assert r.status_code in (400, 401), r.text
    assert r.json()["error"] == "invalid_client", r.text


@pytest.mark.parametrize("make,why", [
    (lambda: kube.mint("rogue"), "a valid cluster token for a workload dir doesn't know"),
    (lambda: kube.forge("sales"), "signed by a key the cluster doesn't publish"),
    (lambda: kube.mint("sales", iat=int(time.time()) - 3600), "expired"),
    (lambda: kube.mint("sales", audience="peak"), "issued for another audience"),
    (lambda: kube.mint("sales", audience="https://kubernetes.default.svc.cluster.local"), "the API server's audience"),
    (lambda: oauth.stolen("peak"), "peak's token presented as sales"),
    (lambda: "", "no assertion"),
])
def test_dir_refuses_assertions_that_dont_prove_sales(make, why):
    refused(oauth.client_credentials("sales", "peak", "leads:read", assertion=make()))


def test_a_static_client_secret_is_never_accepted():
    r = oauth.internal().post(f"{oauth.env.DIR_INTERNAL}/token", data={
        "grant_type": "client_credentials", "client_id": "sales", "client_secret": "anything",
        "audience": "peak", "scope": "leads:read",
    })
    refused(r)


@pytest.mark.mutates
def test_a_deleted_pods_token_stops_working_at_once():
    token = kube.mint("sales")
    assert oauth.client_credentials("sales", "peak", "leads:read", assertion=token).status_code == 200
    some_token = oauth.tokens_as("sales", "peter").access_token
    kube.delete_pod("sales", "sales-0")
    try:
        refused(oauth.client_credentials("sales", "peak", "leads:read", assertion=token))
        # TokenReview runs on introspection too: the deleted pod's token authenticates nothing.
        r = oauth.introspect("sales", some_token, assertion=token)
        assert r.status_code == 401 and r.json()["error"] == "invalid_client", r.text
    finally:
        kube.recreate_pod("sales", "sales-0")
    # The new pod has a new uid: the old token stays dead, the freshly projected one works.
    refused(oauth.client_credentials("sales", "peak", "leads:read", assertion=token))
    assert oauth.client_credentials("sales", "peak", "leads:read").status_code == 200


@pytest.mark.parametrize("client,audience,scope,error", [
    ("peak", "sales", "contacts:read", "unauthorized_client"),   # peak may only act for someone toward sales
    ("sales", "peak", "leads:write", "invalid_scope"),           # the grant is leads:read only
    ("sales", "dir", "leads:read", "invalid_target"),            # RFC 8707: no grant toward dir
])
def test_client_credentials_only_within_a_grant(client, audience, scope, error):
    r = oauth.client_credentials(client, audience, scope)
    assert r.status_code == 400 and r.json()["error"] == error, r.text


def test_the_app_keeps_working_after_its_token_rotates():
    browser = signed_in("sales", "peter")
    kube.rotate("sales", "sales-0")
    assert browser.api("sales", "/api/leads").status_code == 200, "sales reads the file on every use"


@pytest.mark.mutates
def test_the_app_keeps_working_after_its_pod_is_recreated():
    browser = signed_in("sales", "peter")
    kube.delete_pod("sales", "sales-0")
    kube.recreate_pod("sales", "sales-0")
    assert browser.api("sales", "/api/leads").status_code == 200, "the new pod's token, not the dead one"


@pytest.mark.parametrize("assertion,why", [
    (lambda: kube.mint("rogue"), "a workload dir doesn't know"),
    (lambda: oauth.stolen("sales"), "a known workload claiming to be another app"),
])
def test_no_workload_authenticates_as_the_ingestor(assertion, why):
    """The ingestor has no workload: it exists only through federation at dir's public port."""
    refused(oauth.client_credentials("ingestor", "peak", "leads:add", assertion=assertion()))
