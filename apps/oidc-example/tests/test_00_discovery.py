"""What each issuer publishes (OIDC Discovery 1.0, RFC 8414) and what it must not."""

import pytest

from lib import env


class public:
    """Through the ingress (env.public_http, created on first use)."""

    @staticmethod
    def get(url):
        return env.public_http().get(url)


def test_provider_publishes_code_flow_with_s256_only():
    d = public.get(f"{env.IDP}/.well-known/openid-configuration").json()
    assert d["issuer"] == env.IDP
    assert d["response_types_supported"] == ["code"]
    assert d["code_challenge_methods_supported"] == ["S256"]


def test_dir_is_an_openid_provider_for_the_apps():
    d = public.get(f"{env.DIR}/.well-known/openid-configuration").json()
    assert d["issuer"] == env.DIR
    assert d["authorization_endpoint"] == f"{env.DIR}/authorize"
    assert d["end_session_endpoint"] == f"{env.DIR}/logout"
    # Token, introspection and revocation live on the internal port only.
    for key in ("token_endpoint", "introspection_endpoint", "revocation_endpoint"):
        assert d[key].startswith(env.DIR_INTERNAL), key
    assert d["code_challenge_methods_supported"] == ["S256"]
    assert set(d["grant_types_supported"]) == {
        "authorization_code", "refresh_token", "client_credentials",
        "urn:ietf:params:oauth:grant-type:token-exchange",
    }
    # Apps authenticate with their workload token, never with a shared secret. It isn't
    # private_key_jwt (the assertion's issuer is the cluster), so it has its own name.
    assert d["token_endpoint_auth_methods_supported"] == ["kubernetes_service_account_jwt"]
    assert "none" not in d["id_token_signing_alg_values_supported"]


def test_the_apps_read_dirs_metadata_inside_the_cluster():
    """peak and sales can't reach the ingress: dir serves the same metadata on its internal
    port, naming the same issuer, with keys there too."""
    public_doc = public.get(f"{env.DIR}/.well-known/openid-configuration").json()
    internal = env.internal_http()
    d = internal.get(f"{env.DIR_INTERNAL}/.well-known/openid-configuration").json()
    assert d["issuer"] == env.DIR
    assert d["jwks_uri"].startswith(env.DIR_INTERNAL)
    assert {k: v for k, v in d.items() if k != "jwks_uri"} == {k: v for k, v in public_doc.items() if k != "jwks_uri"}
    assert internal.get(d["jwks_uri"]).json() == public.get(public_doc["jwks_uri"]).json()


@pytest.mark.parametrize("base", [env.IDP, env.DIR])
def test_jwks_has_public_keys_only(base):
    config = public.get(f"{base}/.well-known/openid-configuration").json()
    keys = public.get(config["jwks_uri"]).json()["keys"]
    assert keys
    for key in keys:
        assert key.get("kid") and key.get("use", "sig") == "sig"
        assert not {"d", "p", "q", "dp", "dq", "qi"} & key.keys(), "private key material published"


@pytest.mark.parametrize("base", [env.DIR, *env.APP.values()])
def test_health(base):
    assert public.get(f"{base}/healthz").status_code == 200


def test_ingress_sets_transport_headers():
    r = public.get(f"{env.DIR}/healthz")
    assert "max-age" in r.headers["strict-transport-security"]
    assert r.headers["x-content-type-options"] == "nosniff"
