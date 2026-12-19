"""Azure DevOps vssps identity and graph-group API wrappers.

All endpoints in this module live on ``https://vssps.dev.azure.com/{org}/``.
Using the relative-path form ``/{org}/`` returns 404 HTML responses - this
module always constructs the full absolute base URL.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Iterator
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

import requests
from pydantic import Field

from pyado.exceptions import AzureDevOpsBadRequestError, AzureDevOpsNotFoundError
from pyado.raw._core import (
    _ADO_URL_ADAPTER,
    AdoBaseModel,
    ApiCall,
    _batches,
    iter_pages,
)

__all__ = [
    "AccessLevel",
    "GraphGroup",
    "GraphMembership",
    "GraphSubjectKind",
    "GraphUser",
    "IdentityInfo",
    "IdentityMembership",
    "PersonalAccessToken",
    "UserEntitlement",
    "UserEntitlementCreateRequest",
    "delete_graph_membership",
    "get_graph_user",
    "get_identities",
    "get_identities_by_ids",
    "get_vssps_api_call",
    "iter_graph_groups",
    "iter_graph_memberships",
    "iter_graph_users",
    "iter_personal_access_tokens",
    "iter_user_entitlements",
    "list_graph_groups",
    "list_graph_memberships",
    "list_graph_users",
    "list_personal_access_tokens",
    "list_user_entitlements",
    "patch_user_entitlement",
    "post_user_entitlement",
    "put_graph_membership",
    "query_graph_groups",
    "query_graph_users",
]

# User entitlements (licences) live on their own host, not on vssps: the old
# vssps ``memberentitlementmanagement/userentitlements`` path answers 404.
_ENTITLEMENT_HOST = "vsaex.dev.azure.com"
_ENTITLEMENT_VERSION = "7.1-preview.3"


def _entitlement_call(vssps_call: ApiCall) -> ApiCall:
    """Return *vssps_call* retargeted at the user-entitlement (``vsaex``) host."""
    return vssps_call.with_host(_ENTITLEMENT_HOST)


# Full absolute base URL for the vssps service - relative paths return 404.
_VSSPS_URL_TEMPLATE = "https://vssps.dev.azure.com/{org}"


class IdentityInfo(AdoBaseModel):
    """An identity record returned by the vssps identities endpoint."""

    id: str
    provider_display_name: str
    descriptor: str | None = None
    subject_descriptor: str | None = None
    is_active: bool = True
    is_container: bool = False
    members: list[str] = Field(default_factory=list)
    member_of: list[str] = Field(default_factory=list)


class _IdentityInfoResults(AdoBaseModel):
    """Internal: container for identity list results."""

    value: list[IdentityInfo | None]


class GraphGroup(AdoBaseModel):
    """A graph group record returned by the vssps graph/groups endpoint."""

    display_name: str
    descriptor: str
    principal_name: str
    description: str | None = None
    origin: str | None = None
    origin_id: str | None = None
    mail_address: str | None = None
    subject_kind: str


class _GraphGroupResults(AdoBaseModel):
    """Internal: container for graph group list results."""

    value: list[GraphGroup]


def get_vssps_api_call(session: requests.Session, org_name: str) -> ApiCall:
    """Construct an API call targeting the vssps service for an organisation.

    The vssps service requires the full absolute URL
    ``https://vssps.dev.azure.com/{org}``.  Relative paths to the vssps
    service return 404 HTML responses.

    Args:
        session: Authenticated ``requests.Session`` (from
            :func:`~pyado.raw.get_session` or
            :func:`~pyado.raw.get_bearer_session`).
        org_name: Azure DevOps organisation name (the ``{org}`` slug from
            ``https://dev.azure.com/{org}``).

    Returns:
        ApiCall targeting ``https://vssps.dev.azure.com/{org_name}``.
    """
    url = _VSSPS_URL_TEMPLATE.format(org=org_name)
    return ApiCall(
        session=session,
        url=_ADO_URL_ADAPTER.validate_python(url),
    )


def get_identities(
    vssps_call: ApiCall,
    descriptors: list[str],
    *,
    strict: bool = False,
) -> dict[str, IdentityInfo]:
    """Look up identities by subject descriptor.

    ADO answers a ``subjectDescriptors`` query positionally: one entry per
    requested descriptor, in request order, with ``null`` for a descriptor it
    cannot resolve.  The result is therefore keyed by the *requested*
    descriptor, so callers never have to pair inputs and outputs by index.
    Long lists are split into several requests.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        descriptors: Subject descriptors (``aad.``, ``aadgp.``, ``vssgp.`` ...).
        strict: Raise when a descriptor cannot be resolved instead of
            leaving it out of the result.

    Returns:
        Mapping from requested subject descriptor to its IdentityInfo;
        unresolved descriptors are absent unless *strict* is set.

    Raises:
        AzureDevOpsNotFoundError: If *strict* is set and some descriptors
            cannot be resolved.
    """
    result: dict[str, IdentityInfo] = {}
    for batch in _batches(descriptors):
        response = vssps_call.get(
            "_apis",
            "identities",
            parameters={"subjectDescriptors": ",".join(batch)},
            version="7.1",
        )
        items = _IdentityInfoResults.model_validate(response).value
        result.update(
            {
                descriptor: item
                for descriptor, item in zip(batch, items, strict=False)
                if item is not None
            }
        )
    missing = [d for d in descriptors if d not in result]
    if strict and missing:
        message = f"Cannot resolve identities: {', '.join(missing)}"
        raise AzureDevOpsNotFoundError(404, message)
    return result


def iter_graph_groups(vssps_call: ApiCall) -> Iterator[GraphGroup]:
    """Iterate over all graph groups in the organisation.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).

    Yields:
        GraphGroup for each group in the organisation.
    """
    for page in iter_pages(
        vssps_call, "_apis", "graph", "groups", version="7.1-preview.1"
    ):
        yield from _GraphGroupResults.model_validate(page).value


def list_graph_groups(vssps_call: ApiCall) -> list[GraphGroup]:
    """Return all graph groups as a list."""
    return list(iter_graph_groups(vssps_call))


class GraphUser(AdoBaseModel):
    """A graph user record returned by the vssps graph/users endpoint."""

    descriptor: str
    display_name: str
    subject_kind: str
    principal_name: str | None = None
    mail_address: str | None = None
    origin: str | None = None
    origin_id: str | None = None
    is_deleted_in_origin: bool = False


class _GraphUserResults(AdoBaseModel):
    """Internal: container for graph user list results."""

    value: list[GraphUser]


class GraphMembership(AdoBaseModel):
    """A graph membership record linking a member to a container group."""

    container_descriptor: str
    member_descriptor: str


class _GraphMembershipResults(AdoBaseModel):
    """Internal: container for graph membership list results."""

    value: list[GraphMembership]


class PersonalAccessToken(AdoBaseModel):
    """A personal access token as listed by the token admin API.

    The token secret itself is never returned; only metadata.
    """

    display_name: str | None = None
    authorization_id: str | None = None
    scope: str | None = None
    valid_from: datetime | None = None
    valid_to: datetime


class _PersonalAccessTokenPage(AdoBaseModel):
    """Internal: one page of the token admin listing.

    ADO documents the list under ``patTokens`` while some API versions use
    the generic ``value`` envelope; both are accepted.
    """

    value: list[PersonalAccessToken] = Field(default_factory=list)
    pat_tokens: list[PersonalAccessToken] = Field(default_factory=list)
    continuation_token: str | None = None


def iter_personal_access_tokens(
    vssps_call: ApiCall,
    subject_descriptor: str,
    *,
    page_size: int = 100,
) -> Iterator[PersonalAccessToken]:
    """Iterate over all personal access tokens of one user (token admin API).

    Requires a PAT with the *Token Administration* scope.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        subject_descriptor: Subject descriptor of the token owner, e.g.
            ``ConnectionDataIdentity.subject_descriptor`` of the caller.
        page_size: Number of tokens requested per page.

    Yields:
        PersonalAccessToken metadata for each token of the user.
    """
    continuation: str | None = None
    while True:
        parameters: dict[str, int | str | bool] = {"pageSize": page_size}
        if continuation:
            parameters["continuationToken"] = continuation
        response = vssps_call.get(
            "_apis",
            "tokenadmin",
            "personalaccesstokens",
            subject_descriptor,
            parameters=parameters,
            version="7.1-preview.1",
        )
        page = _PersonalAccessTokenPage.model_validate(response)
        yield from page.value
        yield from page.pat_tokens
        continuation = page.continuation_token
        if not continuation:
            return


def list_personal_access_tokens(
    vssps_call: ApiCall,
    subject_descriptor: str,
    *,
    page_size: int = 100,
) -> list[PersonalAccessToken]:
    """Return all personal access tokens of one user (token admin API).

    Requires a PAT with the *Token Administration* scope.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        subject_descriptor: Subject descriptor of the token owner.
        page_size: Number of tokens requested per page.

    Returns:
        PersonalAccessToken metadata for each token of the user.
    """
    return list(
        iter_personal_access_tokens(vssps_call, subject_descriptor, page_size=page_size)
    )


def iter_graph_memberships(
    vssps_call: ApiCall,
    descriptor: str,
) -> Iterator[str]:
    """Iterate over the member descriptors of a group (direction=Down).

    Args:
        vssps_call: vssps-scoped API call (from get_vssps_api_call).
        descriptor: Subject descriptor of the container group.

    Yields:
        Member subject descriptors in sorted order.
    """
    response = vssps_call.get(
        "_apis",
        "graph",
        "memberships",
        descriptor,
        parameters={"direction": "Down"},
        version="7.1-preview.1",
    )
    if not response:
        return
    yield from sorted(
        m.member_descriptor
        for m in _GraphMembershipResults.model_validate(response).value
    )


def list_graph_memberships(
    vssps_call: ApiCall,
    descriptor: str,
) -> list[str]:
    """Return the member descriptors of a group (direction=Down).

    Args:
        vssps_call: vssps-scoped API call (from get_vssps_api_call).
        descriptor: Subject descriptor of the container group.

    Returns:
        Sorted list of member subject descriptors.
    """
    return list(iter_graph_memberships(vssps_call, descriptor))


class AccessLevel(AdoBaseModel):
    """License / access-level information for a user entitlement."""

    licensing_source: str | None = None
    account_license_type: str | None = None
    msdn_license_type: str | None = None
    license_display_name: str | None = None
    status: str | None = None
    status_message: str | None = None
    assignment_source: str | None = None


class UserEntitlement(AdoBaseModel):
    """A user entitlement record pairing a graph user with an access level."""

    id: UUID
    user: GraphUser
    access_level: AccessLevel | None = None


class UserEntitlementCreateRequest(AdoBaseModel):
    """Request body for creating a new user entitlement."""

    user: GraphUser
    access_level: AccessLevel


class _UserEntitlementMembers(AdoBaseModel):
    """Internal: paged list container for user entitlements."""

    members: list[UserEntitlement]
    continuation_token: str | None = None


class _UserEntitlementOperationResult(AdoBaseModel):
    """Internal: operation result returned by the add-entitlement endpoint."""

    is_success: bool
    result: UserEntitlement | None = None
    errors: list[dict[str, Any]] = Field(default_factory=list)


def get_graph_user(vssps_call: ApiCall, descriptor: str) -> GraphUser:
    """Return a single graph user by subject descriptor.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        descriptor: Subject descriptor of the user to retrieve.

    Returns:
        GraphUser for the requested descriptor.
    """
    response = vssps_call.get(
        "_apis",
        "graph",
        "users",
        descriptor,
        version="7.1-preview.1",
    )
    return GraphUser.model_validate(response)


def iter_graph_users(vssps_call: ApiCall) -> Iterator[GraphUser]:
    """Iterate over all graph users in the organisation.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).

    Yields:
        GraphUser for each user in the organisation.
    """
    for page in iter_pages(
        vssps_call, "_apis", "graph", "users", version="7.1-preview.1"
    ):
        yield from _GraphUserResults.model_validate(page).value


def list_graph_users(vssps_call: ApiCall) -> list[GraphUser]:
    """Return all graph users as a list."""
    return list(iter_graph_users(vssps_call))


class IdentityMembership(StrEnum):
    """Which memberships ``get_identities_by_ids`` returns with an identity."""

    NONE = "None"
    DIRECT = "Direct"
    EXPANDED = "Expanded"
    EXPANDED_UP = "ExpandedUp"
    EXPANDED_DOWN = "ExpandedDown"


def get_identities_by_ids(
    vssps_call: ApiCall,
    identity_ids: list[str],
    *,
    query_membership: IdentityMembership = IdentityMembership.NONE,
) -> dict[str, IdentityInfo]:
    """Look up identities by identity id, optionally with their memberships.

    With ``query_membership`` other than ``NONE`` each result carries
    ``members`` / ``member_of`` (identity descriptors in storage-key form).

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        identity_ids: Identity GUIDs.
        query_membership: Memberships to include.

    Returns:
        Mapping from identity id to IdentityInfo; unknown ids are absent.
    """
    result: dict[str, IdentityInfo] = {}
    for batch in _batches(identity_ids):
        response = vssps_call.get(
            "_apis",
            "identities",
            parameters={
                "identityIds": ",".join(batch),
                "queryMembership": query_membership.value,
            },
            version="7.1",
        )
        items = _IdentityInfoResults.model_validate(response).value
        result.update({item.id: item for item in items if item is not None})
    return result


class GraphSubjectKind(StrEnum):
    """Kind of graph subject for :func:`query_graph_subjects`."""

    USER = "User"
    GROUP = "Group"


class _GraphSubjectQuery(AdoBaseModel):
    """Internal: request body of ``graph/subjectquery``."""

    query: str
    subject_kind: list[GraphSubjectKind]


def query_graph_users(vssps_call: ApiCall, query: str) -> list[GraphUser]:
    """Search users by name, mail or principal name (read-only POST).

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        query: Text to search for.

    Returns:
        Matching users.
    """
    response = vssps_call.post(
        "_apis",
        "graph",
        "subjectquery",
        json=_GraphSubjectQuery(
            query=query, subject_kind=[GraphSubjectKind.USER]
        ).model_dump(mode="json", by_alias=True),
        version="7.1-preview.1",
    )
    return _GraphUserResults.model_validate(response).value


def query_graph_groups(vssps_call: ApiCall, query: str) -> list[GraphGroup]:
    """Search groups by name (read-only POST).

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        query: Text to search for.

    Returns:
        Matching groups.
    """
    response = vssps_call.post(
        "_apis",
        "graph",
        "subjectquery",
        json=_GraphSubjectQuery(
            query=query, subject_kind=[GraphSubjectKind.GROUP]
        ).model_dump(mode="json", by_alias=True),
        version="7.1-preview.1",
    )
    return _GraphGroupResults.model_validate(response).value


def put_graph_membership(
    vssps_call: ApiCall,
    subject_descriptor: str,
    container_descriptor: str,
) -> GraphMembership:
    """Add a user (or group) to a group.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        subject_descriptor: Descriptor of the member to add.
        container_descriptor: Descriptor of the group to add the member to.

    Returns:
        GraphMembership describing the new membership link.
    """
    response = vssps_call.put(
        "_apis",
        "graph",
        "memberships",
        subject_descriptor,
        container_descriptor,
        version="7.1-preview.1",
    )
    return GraphMembership.model_validate(response)


def delete_graph_membership(
    vssps_call: ApiCall,
    subject_descriptor: str,
    container_descriptor: str,
) -> None:
    """Remove a user (or group) from a group.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        subject_descriptor: Descriptor of the member to remove.
        container_descriptor: Descriptor of the group to remove the member from.
    """
    vssps_call.delete(
        "_apis",
        "graph",
        "memberships",
        subject_descriptor,
        container_descriptor,
        version="7.1-preview.1",
    )


def iter_user_entitlements(vssps_call: ApiCall) -> Iterator[UserEntitlement]:
    """Iterate over all user entitlements in the organisation.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).

    Yields:
        UserEntitlement for each user in the organisation.
    """
    call = _entitlement_call(vssps_call)
    continuation: str | None = None
    while True:
        response = call.get(
            "_apis",
            "userentitlements",
            parameters={"continuationToken": continuation} if continuation else None,
            version=_ENTITLEMENT_VERSION,
        )
        page = _UserEntitlementMembers.model_validate(response)
        yield from page.members
        continuation = page.continuation_token
        if not continuation:
            return


def list_user_entitlements(vssps_call: ApiCall) -> list[UserEntitlement]:
    """Return all user entitlements as a list."""
    return list(iter_user_entitlements(vssps_call))


def _entitlement_result(response: object) -> UserEntitlement:
    """Return the entitlement of an operation result or raise on failure.

    Raises:
        AzureDevOpsBadRequestError: If the operation reports ``isSuccess`` false.
    """
    outcome = _UserEntitlementOperationResult.model_validate(response)
    if not outcome.is_success or outcome.result is None:
        message = f"User entitlement operation failed: {outcome.errors}"
        raise AzureDevOpsBadRequestError(400, message)
    return outcome.result


def post_user_entitlement(
    vssps_call: ApiCall,
    request: UserEntitlementCreateRequest,
) -> UserEntitlement:
    """Add a user to the organisation with an access level.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        request: Create request specifying the user and desired access level.

    Returns:
        UserEntitlement for the newly added user.
    """
    response = _entitlement_call(vssps_call).post(
        "_apis",
        "userentitlements",
        json=request.model_dump(mode="json", by_alias=True, exclude_none=True),
        version=_ENTITLEMENT_VERSION,
    )
    return _entitlement_result(response)


def patch_user_entitlement(
    vssps_call: ApiCall,
    user_id: UUID,
    access_level: AccessLevel,
) -> UserEntitlement:
    """Update the access level for an existing user entitlement.

    Args:
        vssps_call: vssps-scoped API call (from :func:`get_vssps_api_call`).
        user_id: UUID of the user whose access level should be updated.
        access_level: New access level to apply.

    Returns:
        Updated UserEntitlement.
    """
    patch_doc = [
        {
            "op": "replace",
            "path": "/accessLevel",
            "value": access_level.model_dump(
                mode="json", by_alias=True, exclude_none=True
            ),
        }
    ]
    response = _entitlement_call(vssps_call).patch(
        "_apis",
        "userentitlements",
        str(user_id),
        json=patch_doc,
        version=_ENTITLEMENT_VERSION,
    )
    return _entitlement_result(response)
