"""The mocks' test hooks and kube-mock's projection, as the harness reaches them (hooks-* networks
and the stolen volumes). What only the mocks' own networks reach (TokenReview, the JWKS, idp's
back channel) is checked by services/<mock>/check.py."""

import time

import pytest

from lib import cluster, gha, kube, oauth

KUBE_ISSUER = "https://kubernetes.default.svc.cluster.local"


def pod_uid(namespace: str) -> str:
    return kube.claims(oauth.stolen(namespace))["kubernetes.io"]["pod"]["uid"]


# ---- kube-mock -----------------------------------------------------------------------------------

@pytest.mark.parametrize("namespace", ["peak", "sales", "rogue"])
def test_projected_token_has_the_readme_shape(namespace):
    c = kube.claims(oauth.stolen(namespace))
    assert c["iss"] == KUBE_ISSUER and c["sub"] == f"system:serviceaccount:{namespace}:{namespace}"
    assert c["aud"] == ["dir"] and c["nbf"] == c["iat"] and c["exp"] - c["iat"] == 600 and c["jti"]
    k8s = c["kubernetes.io"]
    assert k8s["namespace"] == namespace
    assert k8s["serviceaccount"]["name"] == namespace and k8s["serviceaccount"]["uid"]
    assert k8s["pod"]["name"] == f"{namespace}-0" and k8s["pod"]["uid"]


def test_rotate_rewrites_the_projected_file():
    before = oauth.stolen("peak")
    kube.rotate("peak", "peak-0")
    assert oauth.stolen("peak") != before


def test_mint_takes_iat_and_audience():
    c = kube.claims(kube.mint("sales", audience="peak", iat=int(time.time()) - 3600))
    assert c["aud"] == ["peak"] and c["exp"] < time.time()


def test_forge_carries_the_same_claims():
    c = kube.claims(kube.forge("sales"))
    assert c["sub"] == "system:serviceaccount:sales:sales" and c["kubernetes.io"]["pod"]["uid"] == pod_uid("sales")


def test_mint_for_an_unknown_pod_is_404():
    r = kube.hooks.post("/_test/tokens", json={"namespace": "nope", "service_account": "nope",
                                               "pod": "nope-0", "audience": "dir"})
    assert r.status_code == 404


@pytest.mark.mutates
def test_a_deleted_pod_is_not_rotated():
    kube.delete_pod("sales", "sales-0")
    try:
        assert kube.hooks.post("/_test/rotate/sales/sales-0").status_code == 409
    finally:
        kube.recreate_pod("sales", "sales-0")


@pytest.mark.mutates
def test_a_recreated_pod_gets_a_new_uid_and_a_fresh_token():
    seeded = pod_uid("sales")
    kube.delete_pod("sales", "sales-0")
    kube.recreate_pod("sales", "sales-0")
    assert pod_uid("sales") != seeded


@pytest.mark.mutates
def test_reset_projects_the_seeded_uid_again():
    seeded = pod_uid("sales")
    kube.delete_pod("sales", "sales-0")
    kube.recreate_pod("sales", "sales-0")
    kube.reset()
    assert pod_uid("sales") == seeded


# ---- gha-mock ------------------------------------------------------------------------------------

def test_run_token_defaults_to_the_readme_token():
    c = kube.claims(gha.hooks.post("/_test/tokens", json={}).json()["token"])
    assert c["iss"] == gha.ISSUER and c["aud"] == gha.AUDIENCE
    assert c["sub"] == "repo:acme/lead-feeds:environment:lead-ingest" and c["environment"] == "lead-ingest"
    assert len(c["sha"]) == 40 and c["exp"] - c["iat"] == 300 and c["nbf"] == c["iat"]


def test_run_token_replaces_claims_and_null_removes_one():
    c = kube.claims(gha.run_token(environment=None, sub="repo:acme/lead-feeds:ref:refs/heads/main",
                                  repository_id=None))
    assert "environment" not in c and "repository_id" not in c
    assert c["sub"] == "repo:acme/lead-feeds:ref:refs/heads/main"


def test_forged_token_carries_the_same_claims():
    assert kube.claims(gha.forged_token())["repository_id"] == "880001"


# ---- idp-mock ------------------------------------------------------------------------------------

def test_idp_account_change_is_accepted():
    r = cluster.idp_hooks.post(f"/_test/accounts/{cluster.env.IDP_SUB['mia']}", json={"email": "mia@new.example"})
    assert r.status_code == 200 and r.json()["email"] == "mia@new.example"


def test_idp_account_change_refuses_other_fields():
    r = cluster.idp_hooks.post(f"/_test/accounts/{cluster.env.IDP_SUB['mia']}", json={"name": "Mallory"})
    assert r.status_code == 400


def test_idp_unknown_account_is_404():
    assert cluster.idp_hooks.post("/_test/accounts/nope", json={"email": "x@example.org"}).status_code == 404
