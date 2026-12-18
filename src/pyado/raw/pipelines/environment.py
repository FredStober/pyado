"""Azure DevOps distributed task environment API wrappers."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Iterator
from datetime import datetime
from enum import IntEnum
from typing import Any, TypeAlias

from pydantic import Field, model_validator

from pyado.raw._core import AdoBaseModel, ApiCall, iter_pages

__all__ = [
    "ApprovalCheckSettings",
    "CheckRunInfo",
    "CheckSuiteAction",
    "CheckSuiteInfo",
    "CheckSuiteUpdateRequest",
    "DeploymentRecordId",
    "EnvironmentCheckId",
    "EnvironmentCheckInfo",
    "EnvironmentDeploymentRecord",
    "EnvironmentId",
    "EnvironmentInfo",
    "EnvironmentRequest",
    "delete_environment",
    "get_environment",
    "get_environment_api_call",
    "iter_environment_checks",
    "iter_environment_deployments",
    "iter_environments",
    "list_environment_checks",
    "list_environment_deployments",
    "list_environments",
    "patch_check_suite",
    "post_environment",
]

EnvironmentId: TypeAlias = int
#: Numeric identifier for an environment deployment record.
DeploymentRecordId: TypeAlias = int
#: Numeric identifier for an environment check configuration.
EnvironmentCheckId: TypeAlias = int

_ENVIRONMENT_API_VERSION = "7.1"
_ENVIRONMENT_DEPLOYMENT_API_VERSION = "7.1"


class _EnvironmentIdentityRef(AdoBaseModel):
    """Identity reference embedded in environment responses."""

    id: str
    display_name: str
    unique_name: str | None = None


class _EnvironmentProjectRef(AdoBaseModel):
    """Project reference embedded in environment responses."""

    id: str
    name: str | None = None


class EnvironmentInfo(AdoBaseModel):
    """Minimal representation of an ADO pipeline environment."""

    id: EnvironmentId
    name: str
    description: str = ""
    created_by: _EnvironmentIdentityRef | None = None
    created_on: datetime | None = None
    last_modified_by: _EnvironmentIdentityRef | None = None
    last_modified_on: datetime | None = None
    project: _EnvironmentProjectRef | None = None


class EnvironmentRequest(AdoBaseModel):
    """Request body for creating a pipeline environment."""

    name: str
    description: str = ""


class _DeploymentRecordOwner(AdoBaseModel, extra="ignore"):
    """Build/run reference embedded in an environment deployment record."""

    id: int | None = None
    name: str = ""


class _DeploymentRecordDefinition(AdoBaseModel, extra="ignore"):
    """Pipeline definition reference embedded in a deployment record."""

    id: int | None = None
    name: str = ""


class EnvironmentDeploymentRecord(AdoBaseModel, extra="ignore"):
    """A single deployment record for a pipeline environment.

    The server writes these records itself when a **deployment job that targets
    the environment** runs; there is no write route (POST, PUT, PATCH and DELETE
    all answer 405).  A build that never reached such a job leaves no record.
    The environment's *Deployments* tab lists exactly these records.
    """

    id: DeploymentRecordId
    definition_name: str = ""
    definition: _DeploymentRecordDefinition | None = None
    plan_id: str | None = None
    stage_name: str | None = None
    job_name: str | None = None
    stage_attempt: int | None = None
    job_attempt: int | None = None
    queue_time: datetime | None = None
    start_time: datetime | None = None
    finish_time: datetime | None = None
    result: str | None = None
    owner: _DeploymentRecordOwner | None = None

    @model_validator(mode="after")
    def _fill_definition_name(self) -> "EnvironmentDeploymentRecord":
        """Take ``definition_name`` from the nested ``definition`` object.

        The API sends the name as ``definition.name``; the flat field was
        always empty.

        Returns:
            This record.
        """
        if not self.definition_name and self.definition is not None:
            self.definition_name = self.definition.name
        return self

    @property
    def build_id(self) -> int | None:
        """The id of the build that ran the deployment job.

        Returns:
            The owner's id, or ``None`` if the record has no owner.
        """
        return self.owner.id if self.owner is not None else None


def get_environment_api_call(
    project_api_call: ApiCall,
    environment_id: EnvironmentId,
) -> ApiCall:
    """Build an environment-scoped API call.

    Args:
        project_api_call: Project-level ADO API call.
        environment_id: Numeric environment ID.

    Returns:
        An ApiCall pointing at the environment resource.
    """
    return project_api_call.build_call(
        "distributedtask",
        "environments",
        environment_id,
        version=_ENVIRONMENT_API_VERSION,
    )


def iter_environments(
    project_api_call: ApiCall,
) -> Iterator[EnvironmentInfo]:
    """Iterate over all pipeline environments in a project.

    Args:
        project_api_call: Project-level ADO API call.

    Yields:
        EnvironmentInfo for each environment in the project.
    """
    for page in iter_pages(
        project_api_call,
        "distributedtask",
        "environments",
        version=_ENVIRONMENT_API_VERSION,
    ):
        for item in page.get("value", []):
            yield EnvironmentInfo.model_validate(item)


def get_environment(
    project_api_call: ApiCall,
    environment_id: EnvironmentId,
) -> EnvironmentInfo:
    """Return a single pipeline environment by ID.

    Args:
        project_api_call: Project-level ADO API call.
        environment_id: Numeric environment ID.

    Returns:
        EnvironmentInfo for the requested environment.
    """
    result = project_api_call.get(
        "distributedtask",
        "environments",
        environment_id,
        version=_ENVIRONMENT_API_VERSION,
    )
    return EnvironmentInfo.model_validate(result)


def post_environment(
    project_api_call: ApiCall,
    request: EnvironmentRequest,
) -> EnvironmentInfo:
    """Create a pipeline environment.

    ADO: POST {project}/_apis/distributedtask/environments

    A pipeline must be authorised for the new environment (see
    :func:`patch_pipeline_permission` with ``PipelineResourceType.ENVIRONMENT``)
    or its deployment job waits at ``Checkpoint.Authorization``.

    Args:
        project_api_call: Project-level ADO API call.
        request: Name and description of the new environment.

    Returns:
        EnvironmentInfo for the created environment.
    """
    result = project_api_call.post(
        "distributedtask",
        "environments",
        version=_ENVIRONMENT_API_VERSION,
        json=request.model_dump(mode="json", by_alias=True),
    )
    return EnvironmentInfo.model_validate(result)


def delete_environment(
    project_api_call: ApiCall,
    environment_id: EnvironmentId,
) -> None:
    """Delete a pipeline environment.

    ADO: DELETE {project}/_apis/distributedtask/environments/{id}

    Args:
        project_api_call: Project-level ADO API call.
        environment_id: Numeric environment ID.
    """
    project_api_call.delete(
        "distributedtask",
        "environments",
        environment_id,
        version=_ENVIRONMENT_API_VERSION,
    )


def iter_environment_deployments(
    env_api_call: ApiCall,
    *,
    top: int | None = None,
) -> Iterator[EnvironmentDeploymentRecord]:
    """Iterate over deployment records for a pipeline environment.

    Args:
        env_api_call: Environment-level ADO API call (from
            get_environment_api_call).
        top: Maximum number of records to return.  When ``None``, the API
            default is used.

    Yields:
        EnvironmentDeploymentRecord for each deployment.
    """
    parameters: dict[str, int | str | bool] = {}
    if top is not None:
        parameters["top"] = top
    result = env_api_call.get(
        "environmentdeploymentrecords",
        parameters=parameters,
        version=_ENVIRONMENT_DEPLOYMENT_API_VERSION,
    )
    for item in result.get("value", []):
        yield EnvironmentDeploymentRecord.model_validate(item)


def list_environments(
    project_api_call: ApiCall,
) -> list[EnvironmentInfo]:
    """Return all pipeline environments in a project as a list."""
    return list(iter_environments(project_api_call))


def list_environment_deployments(
    env_api_call: ApiCall,
    *,
    top: int | None = None,
) -> list[EnvironmentDeploymentRecord]:
    """Return all deployment records for a pipeline environment as a list."""
    return list(iter_environment_deployments(env_api_call, top=top))


_CHECKS_API_VERSION = "7.1-preview.1"


class _CheckTypeRef(AdoBaseModel):
    """Check type reference embedded in EnvironmentCheckInfo."""

    id: str
    name: str


class ApprovalCheckSettings(AdoBaseModel):
    """Settings for an Approval check on a pipeline environment."""

    approvers: list[_EnvironmentIdentityRef] = Field(default_factory=list)
    instructions: str = ""
    requester_cannot_be_approver: bool = False
    required_approver_count: int = 1
    allow_approvers_to_approve_their_own_runs: bool = False


class EnvironmentCheckInfo(AdoBaseModel):
    """A single check configuration on a pipeline environment."""

    id: EnvironmentCheckId
    type: _CheckTypeRef
    settings: ApprovalCheckSettings | None = None
    """Parsed settings of an ``Approval`` check; ``None`` for any other type."""
    settings_raw: dict[str, Any] | None = None
    """The settings object of a check that is not an ``Approval``, unparsed."""
    timeout: int | None = None
    created_by: _EnvironmentIdentityRef | None = None
    created_on: datetime | None = None

    @model_validator(mode="before")
    @classmethod
    def _keep_foreign_settings_raw(cls, data: object) -> object:
        """Parse ``settings`` as approval settings only for an Approval check.

        Returns:
            *data*, with the settings of another check type moved to
            ``settingsRaw`` instead of being read as approval settings (which
            would yield made-up defaults).
        """
        if (
            isinstance(data, dict)
            and isinstance(data.get("settings"), dict)
            and (data.get("type") or {}).get("name") != "Approval"
        ):
            return {**data, "settings": None, "settingsRaw": data["settings"]}
        return data


def iter_environment_checks(
    project_api_call: ApiCall,
    environment_id: EnvironmentId,
) -> Iterator[EnvironmentCheckInfo]:
    """Iterate over all check configurations for a pipeline environment.

    Args:
        project_api_call: Project-level ADO API call.
        environment_id: Numeric environment ID.

    Yields:
        EnvironmentCheckInfo for each check configuration.
    """
    result = project_api_call.get(
        "pipelines",
        "checks",
        "configurations",
        parameters={
            "resourceType": "environment",
            "resourceId": environment_id,
        },
        version=_CHECKS_API_VERSION,
    )
    for item in result.get("value", []):
        yield EnvironmentCheckInfo.model_validate(item)


def list_environment_checks(
    project_api_call: ApiCall,
    environment_id: EnvironmentId,
) -> list[EnvironmentCheckInfo]:
    """Return all check configurations for a pipeline environment as a list."""
    return list(iter_environment_checks(project_api_call, environment_id))


class CheckSuiteAction(IntEnum):
    """Action of :class:`CheckSuiteUpdateRequest` (the wire value is the number)."""

    RERUN = 0
    BYPASS = 1
    DEFER = 2


class CheckSuiteUpdateRequest(AdoBaseModel):
    """Body of :func:`patch_check_suite`."""

    action: CheckSuiteAction
    check_id: str


class CheckRunInfo(AdoBaseModel):
    """One check run of a check suite."""

    id: str
    status: str | None = None
    result_message: str | None = None


class CheckSuiteInfo(AdoBaseModel):
    """The evaluation of the checks on one resource (a check suite)."""

    id: str
    status: str | None = None
    message: str | None = None
    check_runs: list[CheckRunInfo] = Field(default_factory=list)


def patch_check_suite(
    project_api_call: ApiCall,
    check_suite_id: str,
    request: CheckSuiteUpdateRequest,
) -> CheckSuiteInfo:
    """Rerun, bypass or defer one check run of a check suite.

    Only ``7.2-preview.1`` documents this route.  *rerun* needs a completed
    check whose retry interval is 0; *bypass* needs a check that was not
    bypassed and whose suite is still running.

    Args:
        project_api_call: Project-level ADO API call.
        check_suite_id: UUID of the check suite.
        request: Action and the check run to apply it to.

    Returns:
        The updated check suite.
    """
    response = project_api_call.patch(
        "pipelines",
        "checks",
        "runs",
        check_suite_id,
        version="7.2-preview.1",
        json=request.model_dump(mode="json", by_alias=True),
    )
    return CheckSuiteInfo.model_validate(response)
