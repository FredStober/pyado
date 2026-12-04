"""Integration tests for graph user and user entitlement endpoints."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import time

import pytest

from pyado import raw
from pyado.exceptions import (
    AzureDevOpsAuthError,
    AzureDevOpsNotFoundError,
)
from tests.integration.raw._support import console

_READ_BACK_ATTEMPTS = 10
_READ_BACK_DELAY_S = 1.0


def test_graph_users_read(
    token: str,
    org_url: str,
) -> None:
    """List graph users and fetch a single user by descriptor."""
    console.print("\n=== GRAPH USERS (read) ===")
    session = raw.get_session(pat=token)
    org_name = org_url.rstrip("/").rsplit("/", 1)[-1]
    try:
        vssps_call = raw.get_vssps_api_call(session, org_name)
    except AzureDevOpsAuthError:
        pytest.skip(reason="PAT lacks graph scope")

    try:
        users = raw.list_graph_users(vssps_call)
        assert users == list(raw.iter_graph_users(vssps_call))
    except AzureDevOpsAuthError:
        pytest.skip(reason="PAT lacks vso.graph scope")

    console.print(f"  found {len(users)} graph user(s)")

    if users:
        first = users[0]
        console.print(f"  fetching user {first.descriptor!r}")
        try:
            fetched = raw.get_graph_user(vssps_call, first.descriptor)
            assert fetched.descriptor == first.descriptor
        except AzureDevOpsNotFoundError:
            console.print("  get_graph_user returned 404 — skipping single-user check")
        org_call = raw.ApiCall(session=session, url=org_url)
        resolved = raw.get_identities_by_subject_descriptor(
            org_call, [first.descriptor]
        )
        console.print(f"  resolved {len(resolved)} storage key(s)")

    groups = raw.list_graph_groups(vssps_call)
    if groups:
        members = raw.list_graph_memberships(vssps_call, groups[0].descriptor)
        assert members == list(
            raw.iter_graph_memberships(vssps_call, groups[0].descriptor)
        )


def test_personal_access_tokens_read(
    token: str,
    org_url: str,
) -> None:
    """List the caller's own personal access tokens (token admin API)."""
    console.print("\n=== PERSONAL ACCESS TOKENS (read) ===")
    session = raw.get_session(pat=token)
    org_name = org_url.rstrip("/").rsplit("/", 1)[-1]
    vssps_call = raw.get_vssps_api_call(session, org_name)
    # get_connection_data appends ``_apis`` itself, so it needs the bare org URL.
    org_call = raw.ApiCall(session=session, url=org_url)
    descriptor = raw.get_connection_data(org_call).authenticated_user.subject_descriptor
    if descriptor is None:
        pytest.skip(reason="caller has no subject descriptor")

    try:
        tokens = list(raw.iter_personal_access_tokens(vssps_call, descriptor))
    except (AzureDevOpsAuthError, AzureDevOpsNotFoundError):
        pytest.skip(reason="PAT lacks Token Administration scope")
    assert tokens == raw.list_personal_access_tokens(vssps_call, descriptor)
    console.print(f"  found {len(tokens)} personal access token(s)")


def test_user_entitlements_read(
    token: str,
    org_url: str,
) -> None:
    """List user entitlements."""
    console.print("\n=== USER ENTITLEMENTS (read) ===")
    session = raw.get_session(pat=token)
    org_name = org_url.rstrip("/").rsplit("/", 1)[-1]
    vssps_call = raw.get_vssps_api_call(session, org_name)

    try:
        entitlements = raw.list_user_entitlements(vssps_call)
        assert entitlements == list(raw.iter_user_entitlements(vssps_call))
    except AzureDevOpsAuthError:
        pytest.skip(reason="PAT lacks vso.memberentitlementmanagement scope")
    except AzureDevOpsNotFoundError:
        pytest.skip(
            reason="memberentitlementmanagement endpoint not available in this org"
        )

    console.print(f"  found {len(entitlements)} entitlement(s)")


def test_graph_membership_write(
    token: str,
    org_url: str,
) -> None:
    """Add a user to a group and remove it again, restoring the original state.

    The test never touches an existing membership: it picks a (user, group)
    pair where the user is not yet a member, and removes the membership in a
    ``finally`` block.  User entitlements (``post_user_entitlement``,
    ``patch_user_entitlement``) are deliberately not written here because they
    change licences of real users and there is no throwaway user to use; see
    ``_RAW_COVERAGE_SKIP``.
    """
    console.print("\n=== GRAPH MEMBERSHIP (write) ===")
    session = raw.get_session(pat=token)
    org_name = org_url.rstrip("/").rsplit("/", 1)[-1]
    vssps_call = raw.get_vssps_api_call(session, org_name)

    try:
        users = raw.list_graph_users(vssps_call)
        groups = raw.list_graph_groups(vssps_call)
    except (AzureDevOpsAuthError, AzureDevOpsNotFoundError):
        pytest.skip(reason="PAT lacks graph scope")

    pair = None
    # Only real users can be added, and only to ADO-native (vsts) groups:
    # service identities (svc.*) and Entra-backed groups (aadgp.*) are rejected.
    users = [u for u in users if u.subject_kind == "user"]
    for container in (g for g in groups if g.origin == "vsts"):
        try:
            members = set(raw.list_graph_memberships(vssps_call, container.descriptor))
        except (AzureDevOpsAuthError, AzureDevOpsNotFoundError):
            continue
        candidate = next((u for u in users if u.descriptor not in members), None)
        if candidate is not None:
            pair = (candidate, container)
            break
    if pair is None:
        pytest.skip(reason="no user/group pair without an existing membership")

    subject, container = pair
    console.print(f"  add {subject.descriptor!r} to {container.descriptor!r}")
    try:
        membership = raw.put_graph_membership(
            vssps_call, subject.descriptor, container.descriptor
        )
    except (AzureDevOpsAuthError, AzureDevOpsNotFoundError) as exc:
        pytest.skip(reason=f"membership write not permitted: {exc}")
    try:
        console.print(
            f"  added: member={membership.member_descriptor!r}"
            f"  container={membership.container_descriptor!r}"
        )
        # The graph API is eventually consistent: poll instead of asserting once.
        for _ in range(_READ_BACK_ATTEMPTS):
            if subject.descriptor in raw.list_graph_memberships(
                vssps_call, container.descriptor
            ):
                break
            time.sleep(_READ_BACK_DELAY_S)
        else:
            pytest.fail("membership not visible after write")
    finally:
        raw.delete_graph_membership(
            vssps_call, subject.descriptor, container.descriptor
        )
        console.print("  removed membership")
