"""Shared fixtures for integration tests (require a live ADO instance)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import datetime as dt
import pathlib
import random

import pytest

from pyado import raw
from pyado.oop import (
    AzureDevOpsService,
    Organization,
    Project,
    Repository,
)
from tests.integration.raw._support import _load_config

_CFG_PATH = pathlib.Path(__file__).resolve().parents[2] / "test.json"


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Skip the integration tests unless asked for and configured.

    They run only with ``--integration`` (some of them write to the test
    organisation) and only when ``test.json`` exists in the repository root.
    """
    if not config.getoption("--integration"):
        reason = "live test: pass --integration to run it (needs test.json)"
    elif not _CFG_PATH.exists():
        reason = "test.json not found - no ADO credentials available"
    else:
        return
    skip = pytest.mark.skip(reason=reason)
    for item in items:
        if "integration" in str(item.fspath):
            item.add_marker(skip)


@pytest.fixture(scope="session")
def ado_config() -> tuple[str, str, str]:
    """Return (org_url, project_name, access_token) from test.json."""
    return _load_config()


@pytest.fixture(scope="session")
def token(ado_config: tuple[str, str, str]) -> str:
    """Return the ADO access token."""
    _, _, tok = ado_config
    return tok


@pytest.fixture(scope="session")
def org_url(ado_config: tuple[str, str, str]) -> str:
    """Return the ADO organisation URL."""
    url, _, _ = ado_config
    return url


@pytest.fixture(scope="session")
def project_name(ado_config: tuple[str, str, str]) -> str:
    """Return the ADO project name."""
    _, name, _ = ado_config
    return name


@pytest.fixture(scope="session")
def org_api_call(token: str, org_url: str) -> raw.ApiCall:
    """Return an org-level ApiCall."""
    session = raw.get_session(pat=token)
    return raw.ApiCall(session=session, url=f"{org_url}/_apis")


@pytest.fixture(scope="session")
def project_api_call(
    token: str,
    org_url: str,
    project_name: str,
) -> raw.ApiCall:
    """Return a project-level ApiCall."""
    session = raw.get_session(pat=token)
    return raw.ApiCall(session=session, url=f"{org_url}/{project_name}/_apis")


@pytest.fixture(scope="session")
def rng() -> random.Random:
    """Return a seeded random number generator."""
    return random.Random(42)


@pytest.fixture(scope="session")
def run_ts() -> str:
    """Return a UTC timestamp string for use in test artifact names."""
    return dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S")


@pytest.fixture(scope="session")
def svc(org_url: str, token: str) -> AzureDevOpsService:
    """Construct an AzureDevOpsService for the configured instance."""
    return AzureDevOpsService(org=org_url, pat=token)


@pytest.fixture(scope="session")
def org(svc: AzureDevOpsService) -> Organization:
    """Return the Organisation from the service."""
    return svc.org


@pytest.fixture(scope="session")
def proj(org: Organization, project_name: str) -> Project:
    """Return the configured Project, skipping the suite if not found."""
    result = org.get_project(project_name)
    if result is None:
        pytest.skip(f"Project {project_name!r} not found in ADO instance")
    return result


@pytest.fixture(scope="session")
def repo(proj: Project) -> Repository | None:
    """Return the first repository in the project, or None."""
    repos = proj.repos.list_repositories()
    return repos[0] if repos else None
