"""Read-only integration tests for the endpoints added for the ICS consumers.

Everything here only reads (or runs a search query), so it is safe against any
organisation.  Each test skips with a precise reason when the organisation has
no matching data or the token lacks the scope.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import pytest
import requests

from pyado import raw
from pyado.exceptions import AzureDevOpsAuthError
from tests.integration.raw._support import _take, console


def _org_root(org_api_call: raw.ApiCall) -> raw.ApiCall:
    return raw.ApiCall(
        session=org_api_call.session,
        url=org_api_call.url.unicode_string().rstrip("/").removesuffix("/_apis"),
    )


def test_pull_request_by_id_and_iteration_changes(
    org_api_call: raw.ApiCall,
    project_api_call: raw.ApiCall,
) -> None:
    """``git/pullrequests/{id}`` works org- and project-wide; changes page."""
    console.print("\n=== PULL REQUEST BY ID ===")
    prs = _take(raw.iter_pull_requests(project_api_call), 1)
    if not prs:
        pytest.skip(reason="project has no pull requests")
    pr_id = prs[0].pr_id
    by_project = raw.get_pull_request_by_id(project_api_call, pr_id)
    by_org = raw.get_pull_request_by_id(org_api_call, pr_id)
    assert by_project.pr_id == by_org.pr_id == pr_id
    assert by_org.repository.project is not None

    pr_call = raw.get_pull_request_api_call(
        project_api_call, by_project.repository.id, pr_id
    )
    iterations = list(raw.iter_pull_request_iterations(pr_call))
    if iterations:
        changes = _take(
            raw.iter_pull_request_iteration_changes(pr_call, iterations[-1].id), 5
        )
        console.print(f"  iteration {iterations[-1].id}: {len(changes)} change(s)")


def test_security_namespaces_and_acl_info(
    org_api_call: raw.ApiCall,
    project_name: str,
) -> None:
    """List namespaces and read an ACL with its ``inheritPermissions`` flag."""
    console.print("\n=== SECURITY NAMESPACES ===")
    root = _org_root(org_api_call)
    try:
        namespaces = list(raw.iter_security_namespaces(root))
    except AzureDevOpsAuthError:
        pytest.skip(reason="PAT lacks security scope")
    git = next((n for n in namespaces if n.name == "Git Repositories"), None)
    if git is None:
        pytest.skip(reason="no Git Repositories namespace")
    project_id = str(raw.get_project(org_api_call, project_name).id)
    acl = raw.get_namespace_acl_info(
        root,
        git.namespace_id,
        raw.make_git_repo_token(project_id),
        include_extended_info=True,
    )
    console.print(f"  {len(namespaces)} namespaces; project ACL: {acl is not None}")


def test_identity_queries(org_api_call: raw.ApiCall) -> None:
    """Identity lookup by id with memberships; subject queries."""
    console.print("\n=== IDENTITY QUERIES ===")
    vssps = raw.get_vssps_api_call(
        org_api_call.session, org_api_call.url.unicode_string().split("/")[3]
    )
    try:
        groups = _take(raw.iter_graph_groups(vssps), 2)
    except AzureDevOpsAuthError:
        pytest.skip(reason="PAT lacks graph scope")
    if not groups:
        pytest.skip(reason="organisation has no groups")
    descriptors = [g.descriptor for g in groups]
    by_descriptor = raw.get_identities(vssps, descriptors)
    # answers are positional with null for unresolved: the keys are the request
    assert set(by_descriptor) <= set(descriptors)
    if by_descriptor:
        first = next(iter(by_descriptor.values()))
        by_id = raw.get_identities_by_ids(
            vssps, [first.id], query_membership=raw.IdentityMembership.DIRECT
        )
        assert first.id in by_id
    raw.query_graph_groups(vssps, groups[0].display_name[:4])
    raw.query_graph_users(vssps, "a")


def test_download_with_content_type(
    org_api_call: raw.ApiCall,
    project_api_call: raw.ApiCall,
) -> None:
    """``get_ado_url_content`` reports the media type of an ADO URL."""
    console.print("\n=== DOWNLOAD (content type) ===")
    url = project_api_call.url.unicode_string().rstrip("/") + "/git/repositories"
    downloaded = raw.get_ado_url_content(org_api_call.session, url)
    assert downloaded.content_type == "application/json"
    assert downloaded.content


def test_retry_policy_session_still_talks_to_ado(
    org_api_call: raw.ApiCall,
) -> None:
    """A session with the retry adapter mounted keeps working."""
    console.print("\n=== RETRY POLICY ===")
    session = requests.Session()
    session.auth = org_api_call.session.auth
    raw.mount_retries(session, raw.RetryPolicy(max_retries=2))
    call = raw.ApiCall(session=session, url=org_api_call.url)
    assert _take(raw.iter_projects(call), 1)
