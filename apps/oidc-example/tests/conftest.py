import pytest

from lib import cluster, kube
from lib.browser import Browser, signed_in


@pytest.fixture(autouse=True)
def mocks_at_seed():
    """Every test starts with the provider's accounts and the cluster's pods as seeded.
    dir's own data is restored by the tests that change it (DirAdmin.without_role)."""
    cluster.idp_reset()
    kube.reset()
    yield


@pytest.fixture
def browser() -> Browser:
    return Browser()


@pytest.fixture
def session():
    """session(app, who): a browser signed in to that app."""
    return signed_in


@pytest.fixture
def dir_admin() -> cluster.DirAdmin:
    return cluster.DirAdmin()
