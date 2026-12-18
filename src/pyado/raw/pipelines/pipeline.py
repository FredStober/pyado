"""Azure DevOps Pipelines REST API and distributed task wrappers.

Covers the newer ``/pipelines`` endpoints (pipeline runs, pipeline listing)
as well as the distributed task plane (plans, timelines, job feeds, job
events, and environment approvals).
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Iterator
from datetime import datetime
from enum import StrEnum
from typing import Any, TypeAlias
from uuid import UUID

from pydantic import Field, field_serializer
from pydantic.networks import AnyUrl

from pyado.raw._core import AdoBaseModel, ApiCall, _IdentityRef, iter_pages
from pyado.raw.pipelines.build import (
    BuildId,
    BuildLogId,
    BuildLogInfo,
    BuildRecordInfo,
    PlanId,
    TaskId,
    TimelineId,
)
from pyado.raw.pipelines.variable_group import VariableInfo

__all__ = [
    "ApprovalId",
    "JobEventName",
    "JobEventPayload",
    "JobEventResult",
    "JobFeedPayload",
    "JobId",
    "PipelineApproval",
    "PipelineApprovalExpand",
    "PipelineApprovalStatus",
    "PipelineApprovalStep",
    "PipelineApprovalUpdateRequest",
    "PipelineId",
    "PipelineInfo",
    "PipelinePermissionEntry",
    "PipelinePreviewInfo",
    "PipelineRepositoryResource",
    "PipelineResourcePermissions",
    "PipelineResourceType",
    "PipelineRunId",
    "PipelineRunInfo",
    "PipelineRunRepositories",
    "PipelineRunRequest",
    "PipelineRunResources",
    "PipelineRunResult",
    "PipelineRunState",
    "PlanTimelineInfo",
    "TimelineRecordsUpdatePayload",
    "get_job_api_call",
    "get_log_api_call",
    "get_pipeline",
    "get_pipeline_run",
    "get_plan_api_call",
    "get_timeline_api_call",
    "iter_approvals",
    "iter_pipeline_runs",
    "iter_pipelines",
    "iter_plan_timelines",
    "list_approvals",
    "list_pipeline_runs",
    "list_pipelines",
    "make_run_resources",
    "patch_approvals",
    "patch_pipeline_permission",
    "patch_timeline_records",
    "post_job_event",
    "post_job_feed",
    "post_job_logs",
    "post_new_log",
    "post_pipeline_preview",
    "post_pipeline_run",
    "post_plan_timeline",
]

JobId: TypeAlias = UUID
PipelineId: TypeAlias = int
#: Numeric identifier for a pipeline run instance.
PipelineRunId: TypeAlias = int
#: String identifier for a pipeline approval gate.
ApprovalId: TypeAlias = str


class JobEventName(StrEnum):
    """Event name sent to the job completion endpoint."""

    TASK_COMPLETED = "TaskCompleted"


class JobEventResult(StrEnum):
    """Outcome value reported with a job completion event.

    Measured against a live organisation (``TaskCompleted`` on an agentless
    ``InvokeRESTAPI`` job, HTTP 204 for all three):

    * ``SUCCEEDED``: the task and the job succeed, the pipeline continues.
    * ``FAILED``: the task and the job fail.
    * ``SKIPPED``: the task ends ``skipped`` and the job still ``succeeded``,
      so the pipeline continues.
    """

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class PipelineRunState(StrEnum):
    """Possible lifecycle states of a pipeline run."""

    UNKNOWN = "unknown"
    IN_PROGRESS = "inProgress"
    CANCELING = "canceling"
    COMPLETED = "completed"


class PipelineRunResult(StrEnum):
    """Possible outcome values for a completed pipeline run."""

    UNKNOWN = "unknown"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELED = "canceled"


class PipelineApprovalStatus(StrEnum):
    """Possible status values for a pipeline approval step."""

    APPROVED = "approved"
    CANCELED = "canceled"
    FAILED = "failed"
    PENDING = "pending"
    REJECTED = "rejected"
    SKIPPED = "skipped"
    TIMED_OUT = "timedOut"
    UNDEFINED = "undefined"


class PipelineApprovalExpand(StrEnum):
    """Additional details to include when querying pipeline approvals."""

    NONE = "none"
    STEPS = "steps"
    PERMISSIONS = "permissions"


class PipelineInfo(AdoBaseModel):
    """A pipeline definition returned by the Pipelines REST API."""

    id: PipelineId
    revision: int
    name: str
    folder: str
    url: AnyUrl


class _PipelineListResults(AdoBaseModel):
    """Internal: container for pipeline list results."""

    value: list[PipelineInfo]


class PipelineRunInfo(AdoBaseModel):
    """A pipeline run returned by the Pipelines REST API."""

    id: PipelineRunId
    name: str
    state: PipelineRunState
    result: PipelineRunResult | None = None
    pipeline: PipelineInfo
    created_date: datetime
    finished_date: datetime | None = None
    url: AnyUrl
    template_parameters: dict[str, str] | None = None
    variables: dict[str, VariableInfo] | None = None
    final_yaml: str | None = None


class _PipelineRunListResults(AdoBaseModel):
    """Internal: container for pipeline run list results."""

    value: list[PipelineRunInfo]


class PipelineRepositoryResource(AdoBaseModel):
    """Repository resource override of a pipeline run (the branch to run)."""

    ref_name: str


class PipelineRunRepositories(AdoBaseModel):
    """Repository resources of a pipeline run, keyed by alias."""

    self: PipelineRepositoryResource | None = None


class PipelineRunResources(AdoBaseModel):
    """Typed resources of a pipeline run request."""

    repositories: PipelineRunRepositories | None = None


def make_run_resources(branch: str) -> PipelineRunResources:
    """Build run resources that select the branch of the ``self`` repository.

    Args:
        branch: Short (``"main"``) or full (``"refs/heads/main"``) branch name.

    Returns:
        PipelineRunResources with ``repositories.self.refName`` set.
    """
    ref_name = branch if branch.startswith("refs/") else f"refs/heads/{branch}"
    return PipelineRunResources(
        repositories=PipelineRunRepositories(
            self=PipelineRepositoryResource(ref_name=ref_name)
        )
    )


class PipelinePreviewInfo(AdoBaseModel):
    """Response of a preview run: only the compiled YAML is returned."""

    final_yaml: str


class PipelineRunRequest(AdoBaseModel):
    """Request body for triggering a pipeline run.

    ``resources`` takes a :class:`PipelineRunResources` (see
    :func:`make_run_resources`) or, for compatibility, a raw dict.
    ``preview_run`` is set by :func:`post_pipeline_preview`.
    """

    resources: PipelineRunResources | dict[str, Any] | None = None
    preview_run: bool | None = None
    variables: dict[str, VariableInfo] | None = None
    template_parameters: dict[str, str] | None = None
    stages_to_skip: list[str] | None = None


class JobFeedPayload(AdoBaseModel):
    """Payload for the job feed (append timeline record feed) endpoint.

    Send ``count == len(value)``: ADO ignores a ``count`` that disagrees (all
    values are drawn).  See :func:`post_job_feed` for the live-only,
    job-record-targeted behaviour of the feed.

    The agent's own feed protocol also carries ``stepId`` and ``startLine``;
    this model does not, because they changed nothing the portal shows live
    (a line with ``stepId`` of another task was drawn in the pane of the
    selected task, and ``startLine`` had no visible effect).
    """

    value: list[str]
    count: int


class JobEventPayload(AdoBaseModel):
    """Payload for the job event (task completed) endpoint."""

    name: JobEventName
    task_id: TaskId
    job_id: JobId
    result: JobEventResult


class TimelineRecordsUpdatePayload(AdoBaseModel):
    """Payload for the update timeline records endpoint."""

    count: int
    value: list[BuildRecordInfo]


class PipelineApprovalStep(AdoBaseModel):
    """A single step within a pipeline approval."""

    assigned_approver: _IdentityRef
    status: PipelineApprovalStatus
    actual_approver: _IdentityRef | None = None
    comment: str | None = None


class _PipelineApprovalPipelineOwner(AdoBaseModel):
    """Internal: the ``pipeline.owner`` object on a pipeline approval.

    Despite the generic name, this identifies the pipeline *run*
    (build) the approval blocks, not the pipeline definition.
    """

    id: BuildId
    name: str


class _PipelineApprovalPipeline(AdoBaseModel):
    """Internal: the ``pipeline`` object on a pipeline approval."""

    id: PipelineId
    name: str
    owner: _PipelineApprovalPipelineOwner


class PipelineApproval(AdoBaseModel):
    """A pipeline environment approval request."""

    id: ApprovalId
    status: PipelineApprovalStatus
    steps: list[PipelineApprovalStep] = Field(default_factory=list)
    instructions: str | None = None
    blocked_approvers: list[_IdentityRef] = Field(default_factory=list)
    min_required_approvers: int = 1
    created_on: datetime | None = None
    pipeline: _PipelineApprovalPipeline | None = None

    @property
    def build_id(self) -> BuildId | None:
        """Id of the build (pipeline run) this approval blocks.

        ``None`` if the API response did not include pipeline
        ownership info.
        """
        return self.pipeline.owner.id if self.pipeline is not None else None


class _PipelineApprovalResults(AdoBaseModel):
    """Internal: container for approval list results."""

    value: list[PipelineApproval]


class _ApprovalsQuery(AdoBaseModel):
    """Internal: query parameters for the approvals query endpoint."""

    approval_ids: list[ApprovalId] | None = Field(
        default=None, serialization_alias="approvalIds"
    )
    expand: PipelineApprovalExpand | None = Field(
        default=None, serialization_alias="$expand"
    )
    user_ids: list[str] | None = Field(default=None, serialization_alias="userIds")
    state: PipelineApprovalStatus | None = None
    top: int | None = None

    @field_serializer("approval_ids", "user_ids")
    @staticmethod
    def _serialise_id_list(value: list[str] | None) -> str | None:
        """Serialise an ID list to a comma-separated string.

        Returns:
            Comma-separated string of IDs, or ``None`` if the list is ``None``.
        """
        return ",".join(value) if value is not None else None


class PipelineApprovalUpdateRequest(AdoBaseModel):
    """Request body item for patching a pipeline environment approval."""

    approval_id: ApprovalId
    status: PipelineApprovalStatus
    comment: str = ""


# ---------------------------------------------------------------------------
# Pipeline REST API functions
# ---------------------------------------------------------------------------


def iter_pipelines(
    project_api_call: ApiCall,
    *,
    order_by: str | None = None,
) -> Iterator[PipelineInfo]:
    """Iterate over pipelines in the project using the Pipelines REST API.

    This uses the newer ``/pipelines`` endpoint (distinct from the Build
    Definitions API at ``/build/definitions``).

    Args:
        project_api_call: Project-level ADO API call.
        order_by: Optional sort expression (e.g. ``"name asc"``).

    Yields:
        PipelineInfo for each pipeline.
    """
    for page in iter_pages(
        project_api_call,
        "pipelines",
        parameters={"orderBy": order_by} if order_by is not None else None,
        version="7.1",
    ):
        yield from _PipelineListResults.model_validate(page).value


def get_pipeline(
    project_api_call: ApiCall,
    pipeline_id: PipelineId,
    *,
    pipeline_version: int | None = None,
) -> PipelineInfo:
    """Fetch a single pipeline by ID.

    Args:
        project_api_call: Project-level ADO API call.
        pipeline_id: The numeric pipeline ID.
        pipeline_version: Optional specific revision to fetch.

    Returns:
        PipelineInfo for the requested pipeline.
    """
    response = project_api_call.get(
        "pipelines",
        str(pipeline_id),
        parameters=(
            {"pipelineVersion": pipeline_version}
            if pipeline_version is not None
            else None
        ),
        version="7.1",
    )
    return PipelineInfo.model_validate(response)


def iter_pipeline_runs(
    project_api_call: ApiCall,
    pipeline_id: PipelineId,
    *,
    top: int | None = None,
) -> Iterator[PipelineRunInfo]:
    """Iterate over runs for a pipeline.

    Args:
        project_api_call: Project-level ADO API call.
        pipeline_id: The numeric pipeline ID.
        top: Maximum number of runs to return.  When ``None`` the API default
            is used.

    Yields:
        PipelineRunInfo for each run, newest first.
    """
    parameters: dict[str, int | str | bool] = {}
    if top is not None:
        parameters["$top"] = top
    yielded = 0
    for page in iter_pages(
        project_api_call,
        "pipelines",
        str(pipeline_id),
        "runs",
        parameters=parameters or None,
        version="7.1",
    ):
        for run in _PipelineRunListResults.model_validate(page).value:
            if top is not None and yielded >= top:
                return
            yielded += 1
            yield run


def get_pipeline_run(
    project_api_call: ApiCall,
    pipeline_id: PipelineId,
    run_id: PipelineRunId,
) -> PipelineRunInfo:
    """Fetch a single pipeline run by ID.

    The run ID is identical to the build ID - the same entity is exposed
    via both the Pipelines API (``/pipelines/{id}/runs/{runId}``) and the
    Build API (``/build/builds/{buildId}``).

    Args:
        project_api_call: Project-level ADO API call.
        pipeline_id: The numeric pipeline ID.
        run_id: The numeric run (build) ID.

    Returns:
        PipelineRunInfo for the requested run.
    """
    response = project_api_call.get(
        "pipelines",
        str(pipeline_id),
        "runs",
        str(run_id),
        version="7.1",
    )
    return PipelineRunInfo.model_validate(response)


def post_pipeline_run(
    project_api_call: ApiCall,
    pipeline_id: PipelineId,
    request: PipelineRunRequest | None = None,
) -> PipelineRunInfo:
    """Trigger a new run of a pipeline.

    Args:
        project_api_call: Project-level ADO API call.
        pipeline_id: The numeric pipeline ID to trigger.
        request: Optional run parameters (variables, template parameters,
            stages to skip, etc.).  Pass ``None`` to run with defaults.

    Returns:
        PipelineRunInfo describing the newly queued run.
    """
    response = project_api_call.post(
        "pipelines",
        str(pipeline_id),
        "runs",
        version="7.1",
        json=(request or PipelineRunRequest()).model_dump(
            mode="json", by_alias=True, exclude_none=True
        ),
    )
    return PipelineRunInfo.model_validate(response)


def post_pipeline_preview(
    project_api_call: ApiCall,
    pipeline_id: PipelineId,
    request: PipelineRunRequest | None = None,
) -> PipelinePreviewInfo:
    """Compile a pipeline's YAML without running it.

    Sends ``POST pipelines/{id}/runs`` with ``previewRun: true``.  A template
    error is answered with HTTP 400 and a message.

    Args:
        project_api_call: Project-level ADO API call.
        pipeline_id: The numeric pipeline ID.
        request: Optional run parameters (branch via ``resources``, template
            parameters, ...).  ``preview_run`` is forced to ``True``.

    Returns:
        PipelinePreviewInfo with the expanded ``final_yaml``.
    """
    body = (request or PipelineRunRequest()).model_copy(update={"preview_run": True})
    response = project_api_call.post(
        "pipelines",
        str(pipeline_id),
        "runs",
        version="7.1",
        json=body.model_dump(mode="json", by_alias=True, exclude_none=True),
    )
    return PipelinePreviewInfo.model_validate(response)


# ---------------------------------------------------------------------------
# Distributed task API call helpers
# ---------------------------------------------------------------------------


def get_plan_api_call(
    project_api_call: ApiCall,
    hub_name: str,
    plan_id: PlanId,
) -> ApiCall:
    """Get plan API call.

    Returns:
        An ApiCall pointing at the distributed task plan resource.
    """
    return project_api_call.build_call(
        "distributedtask",
        "hubs",
        hub_name,
        "plans",
        plan_id,
    )


def get_timeline_api_call(
    project_api_call: ApiCall,
    hub_name: str,
    plan_id: PlanId,
    timeline_id: TimelineId,
) -> ApiCall:
    """Get timeline API call.

    Returns:
        An ApiCall pointing at the timeline resource.
    """
    api_call = get_plan_api_call(project_api_call, hub_name, plan_id)
    return api_call.build_call("timelines", timeline_id)


def get_job_api_call(
    project_api_call: ApiCall,
    hub_name: str,
    plan_id: PlanId,
    timeline_id: TimelineId,
    job_id: JobId,
) -> ApiCall:
    """Get job API call.

    Returns:
        An ApiCall pointing at the job record resource.
    """
    api_call = get_timeline_api_call(project_api_call, hub_name, plan_id, timeline_id)
    return api_call.build_call("records", job_id)


class PlanTimelineInfo(AdoBaseModel, extra="ignore"):
    """One timeline of a plan.

    A plan always has the root timeline (its id equals the plan id).  An agent
    job that runs ``##vso[task.logdetail]`` adds a second one: those records
    are **not** in the root timeline that ``iter_timeline_records`` reads.
    """

    id: TimelineId
    change_id: int | None = None
    location: str | None = None


class _PlanTimelineInfos(AdoBaseModel):
    value: list[PlanTimelineInfo]


def iter_plan_timelines(plan_api_call: ApiCall) -> Iterator[PlanTimelineInfo]:
    """Iterate over the timelines of a plan.

    Args:
        plan_api_call: Plan-level call (from :func:`get_plan_api_call`).

    Yields:
        The root timeline and any extra timelines (for example the one that
        ``task.logdetail`` records go to).
    """
    response = plan_api_call.get("timelines", version="7.1")
    yield from _PlanTimelineInfos.model_validate(response).value


def post_plan_timeline(plan_api_call: ApiCall, timeline_id: TimelineId) -> None:
    """Create an extra timeline in a plan.

    Behaviour measured against a live organisation: the call answers HTTP 200
    and ``iter_plan_timelines`` then lists it.  Records written to an extra
    timeline are not drawn in the build's root tree.

    Args:
        plan_api_call: Plan-level call.
        timeline_id: The id to give the new timeline.
    """
    plan_api_call.post(
        "timelines",
        version="7.1",
        json={"id": str(timeline_id), "changeId": 0},
    )


def get_log_api_call(
    project_api_call: ApiCall,
    hub_name: str,
    plan_id: PlanId,
    log_id: BuildLogId,
) -> ApiCall:
    """Get job log API call.

    Returns:
        An ApiCall pointing at the job log resource.
    """
    api_call = get_plan_api_call(project_api_call, hub_name, plan_id)
    return api_call.build_call("logs", log_id)


def post_new_log(plan_api_call: ApiCall, path: str) -> BuildLogInfo:
    r"""Create a new log entry in a distributed-task plan.

    Step 1 of the three-step per-record log sequence: POST to the plan's
    logs endpoint to obtain a new numeric log ID.  Call
    :func:`patch_timeline_records` (step 2) to associate the log with a
    timeline record, then :func:`post_job_logs` (step 3) to append content.

    Args:
        plan_api_call: Plan-level ADO API call (from get_plan_api_call).
        path: Path for the log container, conventionally
            ``"logs\\\\<record-uuid>"``.

    Returns:
        BuildLogInfo with the newly assigned numeric log ID and canonical URL.

    Reference:
        POST .../distributedtask/hubs/{hub}/plans/{plan_id}/logs
    """
    response = plan_api_call.post(
        "logs",
        version="7.1-preview.1",
        json={"id": 0, "type": "Container", "path": path},
    )
    log_id = int(response["id"])
    log_call = plan_api_call.build_call("logs", log_id)
    return BuildLogInfo.model_validate(
        {"id": log_id, "type": "Container", "url": str(log_call.url)}
    )


# ---------------------------------------------------------------------------
# Distributed task write functions
# ---------------------------------------------------------------------------


def post_job_feed(job_api_call: ApiCall, payload: JobFeedPayload) -> None:
    """Sends messages to feed of the running task.

    The feed is the *transient live console* of a running build, not a log.
    Behaviour measured against a live organisation (the page was read through
    the browser DOM without reloads, and through the portal's own SignalR
    traffic):

    * **Target the Job record.** ``job_api_call`` must come from
      :func:`get_job_api_call` with the *job* id (the task record's
      ``parent_id``).  The portal subscribes once per build
      (``BuildDetailHub.WatchBuild``) and the server pushes every post, to any
      record, as a ``logConsoleLines`` message carrying that record id.  The
      page appends all of them to **one buffer** that every task and subtask
      pane shows.  The pane is redrawn when a row is selected and when a line
      for the selected row's own job arrives; posting to a *task* record is
      accepted (HTTP 204) and delivered, but its line only appears at the next
      redraw, so a job post is the way to get a line shown immediately.
    * **No separation.**  Two jobs with two tasks and two subtasks each,
      posting concurrently, all appeared in every task and subtask pane.  A
      task (or job) cannot be addressed separately: tag the lines.  A job row
      shows no feed and clears the buffer.
    * **Live only, never persisted.**  A line renders in the open pane within
      about 0.2 s (median; 1.6 s at most) of the POST.  A page reload or
      navigation discards it, and lines sent while no page is open are never
      shown later.  Use :func:`post_job_logs` for anything that must remain
      readable.
    * **No validation.**  Any record id, a completed task or job, a pending
      task, the plan id or another plan's ids all answer 204.  Only the project
      *name* in the URL (instead of its GUID) fails, with HTTP 400.
    * **Size.**  300 and 1000 lines in one call, and single lines of 20 000 and
      200 000 characters, were drawn in full.  ``count`` is ignored.
    * **Not written to the log**; the two are independent.
    * Wait a few seconds after the task starts before the first call; the
      ADO handler waits 10 s so the record is ready.

    Reference: https://github.com/MicrosoftDocs/vsts-rest-api-specs/blob/master
    /specification/distributedTask/7.1/httpExamples/feed/
    POST__distributedtask_AppendTimelineRecordFeed_.json
    """
    job_api_call.post(
        "feed",
        version="7.1-preview.1",
        json=payload.model_dump(mode="json"),
    )


def post_job_logs(log_api_call: ApiCall, message: str) -> None:
    """Sends messages to the log of the running task.

    Behaviour measured against a live organisation:

    * The server ends **every append with a CR LF pair**, so appends are not
      concatenated: appending ``x`` and then ``y`` plus a newline reads back as
      ``x``, CR LF, ``y``, CR LF.  Send whole lines, one append per flush.
    * A multibyte character split across two appends is corrupted; keep each
      append on character boundaries.
    * One append of 4 MiB worked and 16 MiB timed out client-side; stay near
      1 MiB.  Parallel appends were neither lost nor torn (per-thread order is
      kept; the order between threads is not).
    * ``application/octet-stream`` (what this function sends) works with a PAT
      and with the System token; a PAT is rejected for ``text/plain``.
    * An append made before the log is attached to a record is kept.  Text
      appended after ``TaskCompleted`` can be read through the build logs API
      but the portal's task pane does not show it.
    * **The portal reads a log when the page loads.**  Text appended while a
      pane is open never appears in that pane (45 s watched; touching the
      record or selecting the row again did not help): reload the page.  On a
      fresh page, appends made before and after a virtual task was completed
      were shown; a task completed as ``skipped`` shows no log at all.
    * A record that an outsider created has no log until one is allocated
      (:func:`post_new_log`) and attached; a *running agent task* gets one the
      same way (allocate, attach with :func:`patch_timeline_records`, append).

    Reference: https://github.com/MicrosoftDocs/vsts-rest-api-specs/blob/master
    /specification/distributedTask/7.1/httpExamples/logs/
    POST__distributedtask_AppendLogContent_.json
    """
    log_api_call.post(
        version="7.1-preview.1",
        data=message.encode("utf-8"),
    )


def post_job_event(plan_api_call: ApiCall, payload: JobEventPayload) -> None:
    """This notifies the pipeline that the task has completed.

    Authenticate with the build's ``System.AccessToken`` (bearer token); a PAT
    is rejected with HTTP 500 ("session not found").  For an ``InvokeRESTAPI``
    step use the ``id`` and ``parent_id`` of that step's own timeline record
    (found by its display name) as ``task_id`` and ``job_id``, not the
    ``SYSTEM_TASKINSTANCEID`` / ``SYSTEM_JOBID`` variables.  It does not work
    for a *virtual* record you created: ADO answers HTTP 500 ("orchestration
    session … not found") and the record stays ``inProgress``; complete such
    a record with :func:`patch_timeline_records` instead.

    Behaviour measured against a live organisation:

    * The call returns HTTP 204.  ``task_id`` **is** resolved: a made-up
      ``task_id`` with the real ``job_id`` answers HTTP 404 ``No job found with
      identifier ...`` and changes nothing.  The same 404 follows once the job
      has ended; a missing orchestration session gives a different "session ...
      not found" message.
    * ``result`` decides how the task ends, see :class:`JobEventResult`.
    * Only the task is completed.  Records an external writer created and left
      ``inProgress`` are *not* finished here; when the build ends they take the
      **build's** result (``pending`` ones become ``abandoned``), whichever job
      they sit under.
    * An event ``name`` that ADO does not know is accepted (HTTP 204) and does
      nothing, so a typo is not reported.
    * A task that is never completed ends when its job's ``timeoutInMinutes``
      expires: the task is ``canceled`` and the job ``failed`` (a *task*-level
      timeout gives a ``failed`` task instead).

    Reference: https://github.com/MicrosoftDocs/vsts-rest-api-specs/blob/master
    /specification/distributedTask/7.1/httpExamples/events/
    POST_distributedtask_PostEvent.json
    """
    plan_api_call.post(
        "events",
        version="7.1-preview.1",
        json=payload.model_dump(mode="json", by_alias=True),
    )


def patch_timeline_records(
    timeline_api_call: ApiCall,
    payload: TimelineRecordsUpdatePayload,
) -> None:
    """Create or update timeline records.

    This is the low-level write: *payload* must hold complete
    :class:`~pyado.raw.BuildRecordInfo` objects, so a partial update (a few
    fields of an existing record) is not possible here;
    :class:`~pyado.oop.TimelineSession` sends partial writes instead.

    Behaviour measured against a live organisation (the server validates very
    little):

    * The URL must carry the **project id**, not the project name: with the name
      the server answers an empty HTTP 400, while reads accept either.
    * A record id that exists is **overwritten** (an upsert): name, state and
      the other fields change, ``type`` and ``parent_id`` keep their first value.
      A partial update of an unknown id is HTTP 400.  The id of a *native*
      record can be overwritten too, which renames it.
    * ``count`` is ignored.  The same id twice in one batch is HTTP 500; an empty
      batch is HTTP 400; 2000 records in one call were accepted.
    * An explicit ``None`` is ignored (a field cannot be cleared), except that
      ``percent_complete=0`` is stored.  ``result`` cannot be reset either.
      Completing a record clears its ``percent_complete`` and
      ``current_operation``.
    * ``name`` is cut to 512 characters.  An issue of an unknown ``type`` is
      stored as ``error``.  ``warning_count`` / ``error_count`` are derived
      from the issues that were sent and do not fall when the list shrinks.
    * There is no optimistic concurrency; the last writer wins.
    * ``type`` is not validated.  The reader maps unknown types to
      :attr:`~pyado.raw.BuildRecordType.OTHER`.
    * **A dynamic ``Stage`` record breaks the build's results page.**  The
      server accepts it (HTTP 200), but the portal then shows "Build not found"
      instead of the summary, the Errors/Warnings tabs and the stage list, also
      after the build ends; no way to undo this is known.  This function does
      **not** guard against it (it is a thin transport and may legitimately
      patch a *native* Stage, e.g. its ``result``); the :mod:`pyado.oop` layer
      refuses new Stage records.  Callers of this function must not create one.
    * A write into a finished build is accepted and drawn.
    * What the portal draws: a ``Job`` only under a native ``Phase`` (also on the
      stage card and in the Jobs tab); a ``Job`` under a ``Stage`` or another
      ``Job`` gets no row; ``Task`` nesting is drawn two levels deep; ``Phase``
      and ``Checkpoint*`` records are not drawn.
    """
    timeline_api_call.patch(
        "records",
        version="7.1",
        json=payload.model_dump(mode="json", by_alias=True, exclude_defaults=True),
    )


# ---------------------------------------------------------------------------
# Approval functions
# ---------------------------------------------------------------------------


def iter_approvals(
    project_api_call: ApiCall,
    state: PipelineApprovalStatus | None = None,
    *,
    approval_ids: list[ApprovalId] | None = None,
    expand: PipelineApprovalExpand | None = None,
    user_ids: list[str] | None = None,
    top: int | None = None,
) -> Iterator[PipelineApproval]:
    """Iterate over pipeline approvals in the project.

    The underlying endpoint returns at most 250 approvals and does not
    expose a continuation token, so an unfiltered call silently
    truncates once the project has more than 250 approvals of any
    status. ``state`` is applied server-side before that cap, so pass
    it whenever possible - e.g. ``state=PipelineApprovalStatus.PENDING`` -
    to get a much more complete result.  It is **not** a guarantee: the
    endpoint reportedly keeps only a rolling window of recent approvals, so
    approvals of long-stuck gates may be missing even with that filter while
    the timeline checkpoint still shows ``inProgress``.  Do not use the
    absence of an approval as proof that no gate is waiting; cross-check
    the build timeline.

    Args:
        project_api_call: Project-level ADO API call.
        state: Optional status filter, applied server-side. If None,
            all approvals are returned (subject to the 250-row cap
            above).
        approval_ids: Optional list of approval UUIDs to fetch.
        expand: Optional additional details to include in the returned
            approvals (steps and/or permissions).
        user_ids: Optional list of user IDs or descriptors the
            approvals are assigned to.
        top: Optional maximum number of approvals to return.

    Yields:
        PipelineApproval for each matching approval.
    """
    query = _ApprovalsQuery(
        approval_ids=approval_ids,
        expand=expand,
        user_ids=user_ids,
        state=state,
        top=top,
    )
    parameters = query.model_dump(mode="json", by_alias=True, exclude_none=True)
    response = project_api_call.get(
        "pipelines",
        "approvals",
        parameters=parameters or None,
        version="7.1-preview.1",
    )
    yield from _PipelineApprovalResults.model_validate(response).value


class PipelineResourceType(StrEnum):
    """Resource type values for the pipeline resource permissions endpoint."""

    ENDPOINT = "endpoint"
    ENVIRONMENT = "environment"
    QUEUE = "queue"
    REPOSITORY = "repository"
    SECURE_FILE = "securefile"
    VARIABLE_GROUP = "variablegroup"


class PipelinePermissionEntry(AdoBaseModel):
    """Authorization state for a single pipeline or the all-pipelines wildcard."""

    authorized: bool
    authorized_by: _IdentityRef | None = None
    authorized_on: datetime | None = None
    id: PipelineId | None = None


class _PipelineResourceRef(AdoBaseModel):
    """Resource descriptor returned in the pipelinepermissions response body."""

    type: str
    id: str


class PipelineResourcePermissions(AdoBaseModel):
    """Resource-level permissions response from the pipelinepermissions endpoint."""

    resource: _PipelineResourceRef | None = None
    all_pipelines: PipelinePermissionEntry | None = None
    pipelines: list[PipelinePermissionEntry] = Field(default_factory=list)


class _PipelinePermissionRequest(AdoBaseModel):
    """Internal: single-pipeline authorization request body."""

    authorized: bool
    id: PipelineId


def patch_approvals(
    project_api_call: ApiCall,
    updates: list[PipelineApprovalUpdateRequest],
) -> None:
    """Patch one or more pipeline environment approvals.

    Args:
        project_api_call: Project-level ADO API call.
        updates: List of approval updates to apply.
    """
    project_api_call.patch(
        "pipelines",
        "approvals",
        version="7.1-preview.1",
        json=[u.model_dump(mode="json", by_alias=True) for u in updates],
    )


def patch_pipeline_permission(
    project_api_call: ApiCall,
    resource_type: PipelineResourceType,
    resource_id: str,
    pipeline_id: PipelineId,
    *,
    authorized: bool,
) -> PipelineResourcePermissions:
    """Authorize or de-authorize a pipeline to use a protected resource.

    Maps to ``PATCH /{project}/_apis/pipelines/pipelinepermissions/{type}/{id}``.

    **Important - additive semantics:** this endpoint only *adds* authorizations;
    it never removes existing ones.  There is no bulk-replace endpoint.  To
    remove a pipeline authorization you must use the ADO web UI or compare the
    current ADO state against your expected configuration and handle the delta
    manually.

    Args:
        project_api_call: Project-level ADO API call.
        resource_type: The resource category (e.g.
            ``PipelineResourceType.VARIABLE_GROUP``).
        resource_id: String identifier of the resource (numeric ID as a string
            for variable groups and queues; GUID string for environments).
        pipeline_id: Numeric pipeline ID to authorize.
        authorized: ``True`` to grant access, ``False`` to revoke.

    Returns:
        PipelineResourcePermissions reflecting the updated state of the
        resource's authorization list.
    """
    body = {
        "pipelines": [
            _PipelinePermissionRequest(
                authorized=authorized, id=pipeline_id
            ).model_dump(mode="json", by_alias=True)
        ]
    }
    response = project_api_call.patch(
        "pipelines",
        "pipelinepermissions",
        str(resource_type),
        resource_id,
        version="7.1-preview.1",
        json=body,
    )
    return PipelineResourcePermissions.model_validate(response)


def list_pipelines(
    project_api_call: ApiCall,
    order_by: str | None = None,
) -> list[PipelineInfo]:
    """Return all pipelines as a list."""
    return list(iter_pipelines(project_api_call, order_by=order_by))


def list_pipeline_runs(
    project_api_call: ApiCall,
    pipeline_id: PipelineId,
    *,
    top: int | None = None,
) -> list[PipelineRunInfo]:
    """Return all runs for a pipeline as a list."""
    return list(iter_pipeline_runs(project_api_call, pipeline_id, top=top))


def list_approvals(project_api_call: ApiCall) -> list[PipelineApproval]:
    """Return all pending approvals as a list."""
    return list(iter_approvals(project_api_call))
