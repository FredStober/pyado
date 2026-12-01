"""Azure DevOps classic release (Release Management) API wrappers.

Classic releases live on ``vsrm.dev.azure.com``.  Every function accepts the
usual project-level :class:`~pyado.raw.ApiCall` (``dev.azure.com``) and
switches the host itself via :meth:`ApiCall.with_host`.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Iterator
from datetime import datetime
from enum import StrEnum
from typing import Any, TypeAlias

from pydantic import Field

from pyado.raw._core import AdoBaseModel, ApiCall

__all__ = [
    "ReleaseArtifactMetadata",
    "ReleaseDefinitionExpands",
    "ReleaseDefinitionId",
    "ReleaseDefinitionInfo",
    "ReleaseDefinitionQueryOrder",
    "ReleaseEnvironmentId",
    "ReleaseEnvironmentInfo",
    "ReleaseEnvironmentStatus",
    "ReleaseEnvironmentUpdate",
    "ReleaseExpands",
    "ReleaseId",
    "ReleaseInfo",
    "ReleaseQueryOrder",
    "ReleaseStartRequest",
    "ReleaseStatus",
    "delete_release",
    "delete_release_definition",
    "get_release",
    "iter_release_definitions",
    "iter_releases",
    "list_release_definitions",
    "list_releases",
    "patch_release_environment",
    "post_release",
]

#: Numeric identifier of a release.
ReleaseId: TypeAlias = int
#: Numeric identifier of a release definition.
ReleaseDefinitionId: TypeAlias = int
#: Numeric identifier of a release environment (stage instance).
ReleaseEnvironmentId: TypeAlias = int

_VERSION = "7.1"
_VSRM_HOST = "vsrm.dev.azure.com"
_CONTINUATION_HEADER = "x-ms-continuationtoken"


class ReleaseStatus(StrEnum):
    """Status of a release."""

    UNDEFINED = "undefined"
    DRAFT = "draft"
    ACTIVE = "active"
    ABANDONED = "abandoned"


class ReleaseEnvironmentStatus(StrEnum):
    """Status of a release environment (stage)."""

    UNDEFINED = "undefined"
    NOT_STARTED = "notStarted"
    IN_PROGRESS = "inProgress"
    SUCCEEDED = "succeeded"
    CANCELED = "canceled"
    REJECTED = "rejected"
    QUEUED = "queued"
    SCHEDULED = "scheduled"
    PARTIALLY_SUCCEEDED = "partiallySucceeded"


class ReleaseExpands(StrEnum):
    """Sub-resources that can be expanded on releases (``$expand``)."""

    NONE = "none"
    ENVIRONMENTS = "environments"
    ARTIFACTS = "artifacts"
    APPROVALS = "approvals"
    MANUAL_INTERVENTIONS = "manualInterventions"
    VARIABLES = "variables"
    TAGS = "tags"


class ReleaseQueryOrder(StrEnum):
    """Sort order of the release list."""

    DESCENDING = "descending"
    ASCENDING = "ascending"


class ReleaseDefinitionExpands(StrEnum):
    """Sub-resources that can be expanded on release definitions."""

    NONE = "none"
    ENVIRONMENTS = "environments"
    ARTIFACTS = "artifacts"
    TRIGGERS = "triggers"
    VARIABLES = "variables"
    TAGS = "tags"
    LAST_RELEASE = "lastRelease"


class ReleaseDefinitionQueryOrder(StrEnum):
    """Sort order of the release definition list."""

    ID_ASCENDING = "idAscending"
    ID_DESCENDING = "idDescending"
    NAME_ASCENDING = "nameAscending"
    NAME_DESCENDING = "nameDescending"


class _ReleaseIdentity(AdoBaseModel, extra="ignore"):
    """Identity reference embedded in release responses."""

    id: str | None = None
    display_name: str | None = None
    unique_name: str | None = None


class _ReleaseRef(AdoBaseModel, extra="ignore"):
    """Shallow reference to a release or release definition."""

    id: int
    name: str | None = None
    path: str | None = None


class ReleaseEnvironmentInfo(AdoBaseModel, extra="ignore"):
    """A release environment (one stage of a release)."""

    id: ReleaseEnvironmentId
    release_id: ReleaseId | None = None
    name: str = ""
    status: str | None = None
    rank: int | None = None
    definition_environment_id: int | None = None
    trigger_reason: str | None = None
    created_on: datetime | None = None
    modified_on: datetime | None = None
    scheduled_deployment_time: datetime | None = None
    time_to_deploy: float | None = None


class ReleaseInfo(AdoBaseModel, extra="ignore"):
    """A release as returned by the Release API."""

    id: ReleaseId
    name: str
    status: str | None = None
    description: str | None = None
    reason: str | None = None
    created_on: datetime | None = None
    modified_on: datetime | None = None
    created_by: _ReleaseIdentity | None = None
    modified_by: _ReleaseIdentity | None = None
    created_for: _ReleaseIdentity | None = None
    release_definition: _ReleaseRef | None = None
    release_definition_revision: int | None = None
    release_name_format: str | None = None
    keep_forever: bool = False
    tags: list[str] = Field(default_factory=list)
    environments: list[ReleaseEnvironmentInfo] = Field(default_factory=list)


class ReleaseDefinitionInfo(AdoBaseModel, extra="ignore"):
    """A release definition (classic release pipeline)."""

    id: ReleaseDefinitionId
    name: str
    path: str | None = None
    revision: int | None = None
    description: str | None = None
    created_on: datetime | None = None
    modified_on: datetime | None = None
    created_by: _ReleaseIdentity | None = None
    modified_by: _ReleaseIdentity | None = None
    is_deleted: bool = False
    is_disabled: bool = False
    release_name_format: str | None = None
    source: str | None = None


class ReleaseArtifactMetadata(AdoBaseModel):
    """Artifact version to use when creating a release."""

    alias: str
    instance_reference: dict[str, Any]


class ReleaseStartRequest(AdoBaseModel):
    """Request body to create a release."""

    definition_id: ReleaseDefinitionId
    description: str | None = None
    is_draft: bool = False
    reason: str = "manual"
    manual_environments: list[str] | None = None
    artifacts: list[ReleaseArtifactMetadata] = Field(default_factory=list)
    variables: dict[str, dict[str, Any]] | None = None


class ReleaseEnvironmentUpdate(AdoBaseModel):
    """Request body to update the status of a release environment."""

    status: ReleaseEnvironmentStatus
    comment: str | None = None
    scheduled_deployment_time: datetime | None = None
    variables: dict[str, dict[str, Any]] | None = None


class _ReleasePage(AdoBaseModel):
    value: list[dict[str, Any]] = Field(default_factory=list)


def _vsrm(project_api_call: ApiCall) -> ApiCall:
    """Return the project call re-targeted at the release host."""
    return project_api_call.with_host(_VSRM_HOST)


def _iter_pages(
    call: ApiCall,
    path: str,
    parameters: dict[str, int | str | bool],
) -> Iterator[dict[str, Any]]:
    """Yield the items of a release list endpoint, following continuation.

    Yields:
        Each JSON item of every page.
    """
    continuation: str | None = None
    while True:
        page_params = dict(parameters)
        if continuation:
            page_params["continuationToken"] = continuation
        body, headers = call.get(
            "release",
            path,
            parameters=page_params,
            version=_VERSION,
            with_headers=True,
        )
        yield from _ReleasePage.model_validate(body).value
        continuation = headers.get(_CONTINUATION_HEADER)
        if not continuation:
            return


def _query_parameters(
    candidates: dict[str, int | str | datetime | StrEnum | None],
) -> dict[str, int | str | bool]:
    """Drop unset candidates and convert enums and datetimes to strings.

    Returns:
        The query parameters.
    """
    parameters: dict[str, int | str | bool] = {}
    for key, value in candidates.items():
        if value is None:
            continue
        if isinstance(value, StrEnum):
            parameters[key] = value.value
        elif isinstance(value, datetime):
            parameters[key] = value.isoformat()
        else:
            parameters[key] = value
    return parameters


def _release_filters(
    *,
    definition_id: ReleaseDefinitionId | None,
    status: ReleaseStatus | None,
    top: int | None,
    expand: ReleaseExpands | None,
    created_by: str | None,
    min_created_time: datetime | None,
    max_created_time: datetime | None,
    query_order: ReleaseQueryOrder | None,
    search_text: str | None,
    source_branch: str | None,
) -> dict[str, int | str | bool]:
    """Translate the release list filters into query parameters.

    Returns:
        The query parameters.
    """
    candidates: dict[str, int | str | datetime | StrEnum | None] = {
        "definitionId": definition_id,
        "statusFilter": status,
        "$top": top,
        "$expand": expand,
        "createdBy": created_by,
        "minCreatedTime": min_created_time,
        "maxCreatedTime": max_created_time,
        "queryOrder": query_order,
        "searchText": search_text,
        "sourceBranchFilter": source_branch,
    }
    return _query_parameters(candidates)


def iter_releases(
    project_api_call: ApiCall,
    *,
    definition_id: ReleaseDefinitionId | None = None,
    status: ReleaseStatus | None = None,
    top: int | None = None,
    expand: ReleaseExpands | None = None,
    created_by: str | None = None,
    min_created_time: datetime | None = None,
    max_created_time: datetime | None = None,
    query_order: ReleaseQueryOrder | None = None,
    search_text: str | None = None,
    source_branch: str | None = None,
) -> Iterator[ReleaseInfo]:
    """Iterate over the releases of a project (newest first by default).

    Args:
        project_api_call: Project-level ADO API call.
        definition_id: Only return releases of this definition.
        status: Only return releases with this status.
        top: Page size (API default is 50).
        expand: Sub-resource to include in each release.
        created_by: Only releases created by this identity.
        min_created_time: Only releases created at or after this time.
        max_created_time: Only releases created at or before this time.
        query_order: Sort order (default descending).
        search_text: Only releases whose name contains this text.
        source_branch: Only releases of artifacts built from this branch.

    Yields:
        ReleaseInfo for each release.
    """
    parameters = _release_filters(
        definition_id=definition_id,
        status=status,
        top=top,
        expand=expand,
        created_by=created_by,
        min_created_time=min_created_time,
        max_created_time=max_created_time,
        query_order=query_order,
        search_text=search_text,
        source_branch=source_branch,
    )
    for item in _iter_pages(_vsrm(project_api_call), "releases", parameters):
        yield ReleaseInfo.model_validate(item)


def list_releases(
    project_api_call: ApiCall,
    *,
    definition_id: ReleaseDefinitionId | None = None,
    status: ReleaseStatus | None = None,
    top: int | None = None,
    expand: ReleaseExpands | None = None,
    created_by: str | None = None,
    min_created_time: datetime | None = None,
    max_created_time: datetime | None = None,
    query_order: ReleaseQueryOrder | None = None,
    search_text: str | None = None,
    source_branch: str | None = None,
) -> list[ReleaseInfo]:
    """Return all releases of a project as a list."""
    return list(
        iter_releases(
            project_api_call,
            definition_id=definition_id,
            status=status,
            top=top,
            expand=expand,
            created_by=created_by,
            min_created_time=min_created_time,
            max_created_time=max_created_time,
            query_order=query_order,
            search_text=search_text,
            source_branch=source_branch,
        )
    )


def get_release(
    project_api_call: ApiCall,
    release_id: ReleaseId,
    *,
    expand: ReleaseExpands | None = None,
) -> ReleaseInfo:
    """Return a single release including its environments.

    Args:
        project_api_call: Project-level ADO API call.
        release_id: Numeric release id.
        expand: Sub-resource to include (e.g. approvals or tags).

    Returns:
        ReleaseInfo for the release.
    """
    parameters: dict[str, int | str | bool] = {}
    if expand is not None:
        parameters["$expand"] = expand.value
    result = _vsrm(project_api_call).get(
        "release", "releases", release_id, parameters=parameters, version=_VERSION
    )
    return ReleaseInfo.model_validate(result)


def delete_release(project_api_call: ApiCall, release_id: ReleaseId) -> None:
    """Delete a release (it cannot be restored).

    Args:
        project_api_call: Project-level ADO API call.
        release_id: Numeric release id.
    """
    _vsrm(project_api_call).delete("release", "releases", release_id, version=_VERSION)


def delete_release_definition(
    project_api_call: ApiCall, definition_id: ReleaseDefinitionId
) -> None:
    """Delete a release definition (delete its releases first).

    Args:
        project_api_call: Project-level ADO API call.
        definition_id: Numeric release definition id.
    """
    _vsrm(project_api_call).delete(
        "release", "definitions", definition_id, version=_VERSION
    )


def post_release(
    project_api_call: ApiCall, request: ReleaseStartRequest
) -> ReleaseInfo:
    """Create a release from a release definition.

    Args:
        project_api_call: Project-level ADO API call.
        request: Release start metadata.

    Returns:
        ReleaseInfo for the new release.
    """
    result = _vsrm(project_api_call).post(
        "release",
        "releases",
        json=request.model_dump(mode="json", by_alias=True, exclude_none=True),
        version=_VERSION,
    )
    return ReleaseInfo.model_validate(result)


def patch_release_environment(
    project_api_call: ApiCall,
    release_id: ReleaseId,
    environment_id: ReleaseEnvironmentId,
    request: ReleaseEnvironmentUpdate,
) -> ReleaseEnvironmentInfo:
    """Update the status of a release environment (e.g. start a deployment).

    Args:
        project_api_call: Project-level ADO API call.
        release_id: Numeric release id.
        environment_id: Numeric release environment id.
        request: New status and optional comment, schedule or variables.

    Returns:
        ReleaseEnvironmentInfo after the update.
    """
    result = _vsrm(project_api_call).patch(
        "release",
        "releases",
        release_id,
        "environments",
        environment_id,
        json=request.model_dump(mode="json", by_alias=True, exclude_none=True),
        version=_VERSION,
    )
    return ReleaseEnvironmentInfo.model_validate(result)


def _definition_filters(
    *,
    search_text: str | None,
    top: int | None,
    expand: ReleaseDefinitionExpands | None,
    query_order: ReleaseDefinitionQueryOrder | None,
    path: str | None,
    exact_name_match: bool,
) -> dict[str, int | str | bool]:
    """Translate the definition list filters into query parameters.

    Returns:
        The query parameters.
    """
    parameters: dict[str, int | str | bool] = {}
    if search_text is not None:
        parameters["searchText"] = search_text
    if top is not None:
        parameters["$top"] = top
    if expand is not None:
        parameters["$expand"] = expand.value
    if query_order is not None:
        parameters["queryOrder"] = query_order.value
    if path is not None:
        parameters["path"] = path
    if exact_name_match:
        parameters["isExactNameMatch"] = True
    return parameters


def iter_release_definitions(
    project_api_call: ApiCall,
    *,
    search_text: str | None = None,
    top: int | None = None,
    expand: ReleaseDefinitionExpands | None = None,
    query_order: ReleaseDefinitionQueryOrder | None = None,
    path: str | None = None,
    exact_name_match: bool = False,
) -> Iterator[ReleaseDefinitionInfo]:
    """Iterate over the release definitions of a project.

    Args:
        project_api_call: Project-level ADO API call.
        search_text: Only return definitions whose name contains this text.
        top: Page size.
        expand: Sub-resource to include in each definition.
        query_order: Sort order of the definitions.
        path: Only definitions in this folder path.
        exact_name_match: Match ``search_text`` exactly instead of as substring.

    Yields:
        ReleaseDefinitionInfo for each definition.
    """
    parameters = _definition_filters(
        search_text=search_text,
        top=top,
        expand=expand,
        query_order=query_order,
        path=path,
        exact_name_match=exact_name_match,
    )
    for item in _iter_pages(_vsrm(project_api_call), "definitions", parameters):
        yield ReleaseDefinitionInfo.model_validate(item)


def list_release_definitions(
    project_api_call: ApiCall,
    *,
    search_text: str | None = None,
    top: int | None = None,
    expand: ReleaseDefinitionExpands | None = None,
    query_order: ReleaseDefinitionQueryOrder | None = None,
    path: str | None = None,
    exact_name_match: bool = False,
) -> list[ReleaseDefinitionInfo]:
    """Return all release definitions of a project as a list."""
    return list(
        iter_release_definitions(
            project_api_call,
            search_text=search_text,
            top=top,
            expand=expand,
            query_order=query_order,
            path=path,
            exact_name_match=exact_name_match,
        )
    )
