"""ProjectPipelines - the Pipelines section object for a project."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Iterator
from datetime import datetime
from typing import TYPE_CHECKING, Any

from pyado import raw
from pyado.oop.pipelines import _build as _build_helpers
from pyado.oop.pipelines.agent import AgentQueue
from pyado.oop.pipelines.build import Build
from pyado.oop.pipelines.environment import Environment
from pyado.oop.pipelines.pipeline import Pipeline, PipelineRun
from pyado.oop.pipelines.pipeline_library import PipelineLibrary
from pyado.oop.pipelines.task_group import TaskGroup
from pyado.oop.pipelines.variable_group import VariableGroup
from pyado.oop.settings.service_endpoint import ServiceEndpoint
from pyado.raw import (
    AgentQueueId,
    BuildDetails,
    BuildExpand,
    BuildId,
    BuildRecordInfo,
    BuildSearchCriteria,
    BuildStatus,
    EnvironmentId,
    PipelineApproval,
    PipelineApprovalStatus,
    PipelineDefinitionInfo,
    PipelineId,
    PipelineRunId,
    ReleaseDefinitionExpands,
    ReleaseDefinitionId,
    ReleaseDefinitionInfo,
    ReleaseDefinitionQueryOrder,
    ReleaseEnvironmentId,
    ReleaseEnvironmentInfo,
    ReleaseEnvironmentUpdate,
    ReleaseExpands,
    ReleaseId,
    ReleaseInfo,
    ReleaseQueryOrder,
    ReleaseStartRequest,
    ReleaseStatus,
    ServiceEndpointCreateRequest,
    ServiceEndpointId,
    TaskGroupCreateRequest,
    TaskGroupId,
    TimelineId,
    VariableGroupId,
    VariableInfo,
)

if TYPE_CHECKING:
    from pyado.oop.project import Project
    from pyado.oop.repos.repository import Repository


class ProjectPipelines:
    """The Pipelines section of a project.

    Accessed via ``project.pipelines``.  Exposes all pipeline, build,
    approval, environment, agent queue, and library operations that belong
    to the ADO Pipelines section.

    Attributes:
        _project: The owning Project.
    """

    def __init__(self, project: "Project") -> None:
        """Construct a ProjectPipelines section.

        Args:
            project: The Project this section belongs to.
        """
        self._project = project
        self._library: PipelineLibrary | None = None

    @property
    def library(self) -> PipelineLibrary:
        """The Pipeline Library sub-section (variable groups, secure files)."""
        if self._library is None:
            self._library = PipelineLibrary(self._project)
        return self._library

    # ------------------------------------------------------------------
    # Pipelines
    # ------------------------------------------------------------------

    def iter_pipelines(self) -> Iterator[Pipeline]:
        """Iterate over all pipeline definitions in the project.

        Yields:
            Pipeline for each pipeline definition.
        """
        for info in raw.iter_pipelines(self._project.api_call):
            yield Pipeline(self._project, info.id, info.name, info)

    def create_pipeline(
        self,
        name: str,
        *,
        repository: "Repository",
        yaml_path: str,
        branch: str,
        folder: str | None = None,
        queue: AgentQueue | None = None,
        report_build_status: bool = False,
    ) -> Pipeline:
        """Create a YAML pipeline definition.

        Args:
            name: Pipeline name.
            repository: Azure Repos repository that holds the YAML file.
            yaml_path: Path of the YAML file in the repository.
            branch: Default branch (short or full ref).
            folder: Pipeline folder path as ADO writes it; the root by default.
            queue: Agent queue of the definition.  The first queue of the
                project when omitted.
            report_build_status: Show the build status badge on the repo.

        Returns:
            Pipeline wrapping the new definition.

        Raises:
            LookupError: If no *queue* was given and the project has none.
        """
        if queue is None:
            first = next(self.iter_agent_queues(), None)
            if first is None:
                message = "project has no agent queue"
                raise LookupError(message)
            queue = first
        default_branch = (
            branch if branch.startswith("refs/") else f"refs/heads/{branch}"
        )
        request = raw.BuildDefinitionCreateRequest(
            name=name,
            path=folder if folder is not None else "\\",
            queue=raw.BuildDefinitionQueue(id=queue.id),
            process=raw.BuildDefinitionProcess(yaml_filename=yaml_path),
            repository=raw.BuildDefinitionRepository(
                id=str(repository.id),
                name=repository.name,
                default_branch=default_branch,
                properties={"reportBuildStatus": str(report_build_status).lower()},
            ),
        )
        info = raw.post_build_definition(self._project.api_call, request)
        return Pipeline(self._project, info.id, info.name)

    def get_pipeline(self, name: str) -> Pipeline:
        """Return a pipeline by name.

        Args:
            name: Pipeline name (case-sensitive).

        Returns:
            Pipeline wrapping the requested pipeline.

        Raises:
            KeyError: If no pipeline with the given name exists.
        """
        for pipeline in self.iter_pipelines():
            if pipeline.name == name:
                return pipeline
        raise KeyError(name)

    def get_pipeline_by_id(self, pipeline_id: PipelineId) -> Pipeline:
        """Return a pipeline by numeric ID.

        The result is stored in (or retrieved from) the service cache so
        that ``build.pipeline`` and ``project.pipelines.get_pipeline_by_id``
        return the same object for the same pipeline.

        Args:
            pipeline_id: Numeric pipeline ID.

        Returns:
            Pipeline wrapping the requested pipeline.
        """
        service = self._project._service  # ruff: ignore[private-member-access]
        cache_key = str(self._project.api_call.url) + "/pipelines/" + str(pipeline_id)

        def _make() -> Pipeline:
            info = raw.get_pipeline(self._project.api_call, pipeline_id)
            return Pipeline(self._project, info.id, info.name, info)

        return service.oop_api.get_or_cache(cache_key, _make)

    def list_pipelines(self) -> list[Pipeline]:
        """Return all pipeline definitions in the project as a list."""
        return list(self.iter_pipelines())

    def iter_pipeline_definitions(
        self,
        *,
        name_filter: str | None = None,
    ) -> Iterator[PipelineDefinitionInfo]:
        """Iterate over pipeline definitions (Build API) in the project.

        Returns richer definition metadata than :meth:`iter_pipelines`
        (which uses the Pipelines v2 API).  Use this when you need fields
        such as the YAML file path or the queue/pool reference.

        Args:
            name_filter: Optional name substring filter passed to the API.

        Yields:
            PipelineDefinitionInfo for each matching definition.
        """
        yield from raw.iter_pipeline_definitions(
            self._project.api_call, name_filter=name_filter
        )

    def list_pipeline_definitions(
        self,
        *,
        name_filter: str | None = None,
    ) -> list[PipelineDefinitionInfo]:
        """Return pipeline definitions in the project as a list."""
        return list(self.iter_pipeline_definitions(name_filter=name_filter))

    # ------------------------------------------------------------------
    # Builds
    # ------------------------------------------------------------------

    def iter_builds(
        self,
        *,
        definition_id: PipelineId | None = None,
        status_filter: BuildStatus | None = None,
        branch_name: str | None = None,
        top: int | None = None,
    ) -> Iterator[Build]:
        """Iterate over builds in the project.

        Args:
            definition_id: Filter by pipeline definition ID.
            status_filter: Filter by build status (e.g.
                ``BuildStatus.COMPLETED``).
            branch_name: Filter by source branch ref name
                (e.g. ``"refs/heads/main"``).
            top: Maximum number of builds to return.

        Yields:
            Build for each matching build.
        """
        service = self._project._service  # ruff: ignore[private-member-access]
        for info in raw.iter_builds(
            self._project.api_call,
            search_criteria=BuildSearchCriteria(
                definition_id=definition_id,
                status_filter=status_filter,
                branch_name=branch_name,
                top=top,
            ),
        ):
            build_api_call = raw.get_build_api_call(self._project.api_call, info.id)
            yield Build(self._project, build_api_call, info, service)

    def get_build(self, build_id: BuildId, *, lazy: bool = False) -> Build:
        """Return a build by numeric ID.

        Args:
            build_id: Numeric build ID.
            lazy: If true, make no request now: the build details load on first
                access of :attr:`Build.info` (or ``status``, ``result`` ...) and
                existence is not checked.  Use it when only sub-resources
                (timeline, logs ...) are needed.

        Returns:
            Build wrapping the requested build.
        """
        service = self._project._service  # ruff: ignore[private-member-access]
        build_api_call = raw.get_build_api_call(self._project.api_call, build_id)
        info = None if lazy else raw.get_build_details(build_api_call)
        return Build(self._project, build_api_call, info, service)

    def iter_timeline_records(
        self, build_id: BuildId, timeline_id: TimelineId | None = None
    ) -> Iterator[BuildRecordInfo]:
        """Iterate over the timeline records of a build in one request.

        Args:
            build_id: Numeric build ID.
            timeline_id: A sub-timeline id, or ``None`` for the root timeline.

        Yields:
            BuildRecordInfo for each timeline entry.
        """
        build_api_call = raw.get_build_api_call(self._project.api_call, build_id)
        yield from raw.iter_timeline_records(build_api_call, timeline_id)

    def list_timeline_records(
        self, build_id: BuildId, timeline_id: TimelineId | None = None
    ) -> list[BuildRecordInfo]:
        """Return the timeline records of a build as a list (one request).

        Args:
            build_id: Numeric build ID.
            timeline_id: A sub-timeline id, or ``None`` for the root timeline.
        """
        return list(self.iter_timeline_records(build_id, timeline_id))

    def start_build(
        self,
        pipeline_id: PipelineId,
        *,
        source_branch: str | None = None,
        source_version: str | None = None,
        parameters: dict[str, str] | None = None,
    ) -> Build:
        """Queue a new build run for a pipeline.

        Args:
            pipeline_id: The ID of the pipeline to run.
            source_branch: Source branch to build (e.g.
                ``"refs/heads/main"``).  Uses the definition default when
                omitted.
            source_version: Commit SHA to build.  Uses the branch HEAD when
                omitted.
            parameters: Optional key/value pairs passed to the pipeline as
                template parameters.

        Returns:
            Build for the newly queued build run.
        """
        service = self._project._service  # ruff: ignore[private-member-access]
        details = _build_helpers.start_build(
            self._project.api_call,
            pipeline_id,
            source_branch=source_branch,
            source_version=source_version,
            parameters=parameters,
        )
        build_api_call = raw.get_build_api_call(self._project.api_call, details.id)
        return Build(self._project, build_api_call, details, service)

    def get_build_with_expand(
        self,
        build_id: BuildId,
        expand: BuildExpand,
    ) -> Build:
        """Return a build with a specific expand mode.

        Args:
            build_id: Numeric build ID.
            expand: ``$expand`` value to include extra data in the response.

        Returns:
            Build wrapping the requested build with expanded info.
        """
        service = self._project._service  # ruff: ignore[private-member-access]
        build_api_call = raw.get_build_api_call(self._project.api_call, build_id)
        info = raw.get_build_details(build_api_call, expand=expand)
        return Build(self._project, build_api_call, info, service, expand)

    def get_latest_build(
        self,
        pipeline_id: PipelineId,
        *,
        branch_name: str | None = None,
    ) -> Build | None:
        """Return the most recent build for a pipeline, or ``None``.

        Args:
            pipeline_id: The ID of the pipeline to look up builds for.
            branch_name: Optional branch filter.

        Returns:
            The most recent Build, or ``None`` if no builds exist.
        """
        return next(
            iter(
                self.iter_builds(
                    definition_id=pipeline_id, branch_name=branch_name, top=1
                )
            ),
            None,
        )

    def list_builds(
        self,
        *,
        definition_id: PipelineId | None = None,
        status_filter: BuildStatus | None = None,
        branch_name: str | None = None,
        top: int | None = None,
    ) -> list[Build]:
        """Return builds in the project as a list."""
        return list(
            self.iter_builds(
                definition_id=definition_id,
                status_filter=status_filter,
                branch_name=branch_name,
                top=top,
            )
        )

    # ------------------------------------------------------------------
    # Pipeline runs (Pipelines v2 API)
    # ------------------------------------------------------------------

    def iter_runs(
        self,
        pipeline_id: PipelineId,
        *,
        top: int | None = None,
    ) -> Iterator[PipelineRun]:
        """Iterate over all runs of a specific pipeline.

        Args:
            pipeline_id: The ID of the pipeline to iterate runs for.
            top: Maximum number of runs to return.

        Yields:
            PipelineRun for each run, in API-returned order (newest first).
        """
        for info in raw.iter_pipeline_runs(
            self._project.api_call, pipeline_id, top=top
        ):
            yield PipelineRun(self.get_pipeline_by_id(pipeline_id), info)

    def list_runs(
        self,
        pipeline_id: PipelineId,
        *,
        top: int | None = None,
    ) -> list[PipelineRun]:
        """Return all runs of a specific pipeline as a list.

        Args:
            pipeline_id: The ID of the pipeline to list runs for.
            top: Maximum number of runs to return.

        Returns:
            List of PipelineRun, in API-returned order (newest first).
        """
        return list(self.iter_runs(pipeline_id, top=top))

    def get_run(self, pipeline_id: PipelineId, run_id: PipelineRunId) -> PipelineRun:
        """Return a specific pipeline run by ID.

        Args:
            pipeline_id: The ID of the pipeline the run belongs to.
            run_id: Numeric run ID.

        Returns:
            PipelineRun wrapping the requested run.
        """
        info = raw.get_pipeline_run(self._project.api_call, pipeline_id, run_id)
        return PipelineRun(self.get_pipeline_by_id(pipeline_id), info)

    # ------------------------------------------------------------------
    # Approvals
    # ------------------------------------------------------------------

    def iter_approvals(
        self,
        state: PipelineApprovalStatus | None = None,
    ) -> Iterator[PipelineApproval]:
        """Iterate over pipeline environment approvals in the project.

        Args:
            state: Optional status filter.  When ``None``, approvals in all
                states are returned.

        Yields:
            PipelineApproval for each matching approval.
        """
        yield from raw.iter_approvals(self._project.api_call, state=state)

    def approve(
        self,
        approval_id: str,
        *,
        comment: str = "",
    ) -> None:
        """Approve a pending pipeline environment approval.

        Args:
            approval_id: UUID string of the approval to approve.
            comment: Optional comment to attach to the approval.
        """
        _build_helpers.approve_pipeline(
            self._project.api_call, approval_id, comment=comment
        )

    def reject(
        self,
        approval_id: str,
        *,
        comment: str = "",
    ) -> None:
        """Reject a pending pipeline environment approval.

        Args:
            approval_id: UUID string of the approval to reject.
            comment: Optional comment to attach to the rejection.
        """
        _build_helpers.reject_pipeline(
            self._project.api_call, approval_id, comment=comment
        )

    def list_approvals(
        self,
        state: PipelineApprovalStatus | None = None,
    ) -> list[PipelineApproval]:
        """Return pipeline environment approvals as a list."""
        return list(self.iter_approvals(state=state))

    # ------------------------------------------------------------------
    # Environments
    # ------------------------------------------------------------------

    def iter_environments(self) -> Iterator[Environment]:
        """Iterate over all pipeline environments in the project.

        Yields:
            Environment for each environment in the project.
        """
        for info in raw.iter_environments(self._project.api_call):
            env_api_call = raw.get_environment_api_call(self._project.api_call, info.id)
            yield Environment(self._project, env_api_call, info)

    def create_environment(
        self, name: str, *, description: str | None = None
    ) -> Environment:
        """Create a pipeline environment.

        A pipeline must be authorised for the environment before its
        deployment job can run, otherwise the job waits at
        ``Checkpoint.Authorization``.  Use
        :meth:`Pipeline.authorize_resource` with
        ``PipelineResourceType.ENVIRONMENT`` and ``str(environment.id)``.

        Args:
            name: Environment name.
            description: Optional description.

        Returns:
            Environment wrapping the newly created environment.
        """
        info = raw.post_environment(
            self._project.api_call,
            raw.EnvironmentRequest(name=name, description=description or ""),
        )
        env_api_call = raw.get_environment_api_call(self._project.api_call, info.id)
        return Environment(self._project, env_api_call, info)

    def get_environment_by_id(self, environment_id: EnvironmentId) -> Environment:
        """Return a pipeline environment by numeric ID.

        Args:
            environment_id: Numeric environment ID.

        Returns:
            Environment wrapping the requested environment.
        """
        env_api_call = raw.get_environment_api_call(
            self._project.api_call, environment_id
        )
        info = raw.get_environment(self._project.api_call, environment_id)
        return Environment(self._project, env_api_call, info)

    def get_environment(self, name: str) -> Environment:
        """Return a pipeline environment by name.

        Args:
            name: Environment name (case-sensitive).

        Returns:
            Environment wrapping the requested environment.

        Raises:
            KeyError: If no environment with the given name exists.
        """
        for env in self.iter_environments():
            if env.name == name:
                return env
        raise KeyError(name)

    def list_environments(self) -> list[Environment]:
        """Return all pipeline environments in the project as a list."""
        return list(self.iter_environments())

    # ------------------------------------------------------------------
    # Agent queues
    # ------------------------------------------------------------------

    def iter_agent_queues(self) -> Iterator[AgentQueue]:
        """Iterate over all agent queues in the project.

        Yields:
            AgentQueue for each agent queue in the project.
        """
        for info in raw.iter_agent_queues(self._project.api_call):
            yield AgentQueue(self._project, info)

    def get_agent_queue(self, name: str) -> AgentQueue:
        """Return an agent queue by name.

        Args:
            name: Agent queue name (case-sensitive).

        Returns:
            AgentQueue wrapping the requested queue.

        Raises:
            KeyError: If no agent queue with the given name exists.
        """
        for queue in self.iter_agent_queues():
            if queue.name == name:
                return queue
        raise KeyError(name)

    def get_agent_queue_by_id(self, queue_id: AgentQueueId) -> AgentQueue:
        """Return an agent queue by numeric ID.

        Args:
            queue_id: Numeric agent queue ID.

        Returns:
            AgentQueue wrapping the requested queue.
        """
        info = raw.get_agent_queue(self._project.api_call, queue_id)
        return AgentQueue(self._project, info)

    def list_agent_queues(self) -> list[AgentQueue]:
        """Return all agent queues in the project as a list."""
        return list(self.iter_agent_queues())

    # ------------------------------------------------------------------
    # Service endpoints
    # ------------------------------------------------------------------

    def iter_service_endpoints(self) -> Iterator[ServiceEndpoint]:
        """Iterate over all service connections in the project.

        Yields:
            ServiceEndpoint for each service connection.
        """
        for info in raw.iter_service_endpoints(self._project.api_call):
            yield ServiceEndpoint(self._project, info)

    def get_service_endpoint(self, name: str) -> ServiceEndpoint:
        """Return a service connection by name.

        Args:
            name: Service connection name (case-sensitive).

        Returns:
            ServiceEndpoint wrapping the requested connection.

        Raises:
            KeyError: If no service connection with the given name exists.
        """
        for endpoint in self.iter_service_endpoints():
            if endpoint.name == name:
                return endpoint
        raise KeyError(name)

    def get_service_endpoint_by_id(
        self, endpoint_id: ServiceEndpointId
    ) -> ServiceEndpoint:
        """Return a service connection by UUID.

        Args:
            endpoint_id: UUID of the service connection.

        Returns:
            ServiceEndpoint wrapping the requested connection.
        """
        info = raw.get_service_endpoint(self._project.api_call, endpoint_id)
        return ServiceEndpoint(self._project, info)

    def create_service_endpoint(
        self, request: ServiceEndpointCreateRequest
    ) -> ServiceEndpoint:
        """Create a new service connection in the project.

        Args:
            request: Create request specifying the name, type, URL,
                authorization, and project references.

        Returns:
            ServiceEndpoint wrapping the newly created connection.
        """
        info = raw.post_service_endpoint(self._project.org.api_call, request)
        return ServiceEndpoint(self._project, info)

    def list_service_endpoints(self) -> list[ServiceEndpoint]:
        """Return all service connections in the project as a list."""
        return list(self.iter_service_endpoints())

    # ------------------------------------------------------------------
    # Task groups
    # ------------------------------------------------------------------

    def iter_task_groups(self) -> "Iterator[TaskGroup]":
        """Iterate over all task groups in the project.

        Yields:
            TaskGroup for each task group in the project.
        """
        for info in raw.iter_task_groups(self._project.api_call):
            yield TaskGroup(self._project, info)

    def get_task_group(self, name: str) -> TaskGroup:
        """Return a task group by name.

        Args:
            name: Task group name (case-sensitive).

        Returns:
            TaskGroup wrapping the requested task group.

        Raises:
            KeyError: If no task group with the given name exists.
        """
        for task_group in self.iter_task_groups():
            if task_group.name == name:
                return task_group
        raise KeyError(name)

    def get_task_group_by_id(self, task_group_id: TaskGroupId) -> TaskGroup:
        """Return a task group by UUID.

        Args:
            task_group_id: UUID of the task group.

        Returns:
            TaskGroup wrapping the requested task group.
        """
        info = raw.get_task_group(self._project.api_call, task_group_id)
        return TaskGroup(self._project, info)

    def create_task_group(self, request: TaskGroupCreateRequest) -> TaskGroup:
        """Create a new task group in the project.

        Args:
            request: Create request specifying the name and tasks.

        Returns:
            TaskGroup wrapping the newly created task group.
        """
        info = raw.post_task_group(self._project.api_call, request)
        return TaskGroup(self._project, info)

    def list_task_groups(self) -> "list[TaskGroup]":
        """Return all task groups in the project as a list."""
        return list(self.iter_task_groups())

    # ------------------------------------------------------------------
    # Build details (convenience aliases used by Build.retry, etc.)
    # ------------------------------------------------------------------

    def get_build_details(
        self,
        build_id: BuildId,
        *,
        expand: BuildExpand | None = None,
    ) -> "BuildDetails":
        """Return raw BuildDetails for a build ID.

        Args:
            build_id: Numeric build ID.
            expand: Optional expand mode.

        Returns:
            BuildDetails from the API.
        """
        build_api_call = raw.get_build_api_call(self._project.api_call, build_id)
        return raw.get_build_details(build_api_call, expand=expand)

    # ------------------------------------------------------------------
    # Variable groups (forwarded to library for backwards compatibility)
    # ------------------------------------------------------------------

    def iter_variable_groups(self) -> "Iterator[VariableGroup]":
        """Iterate over all variable groups in the project.

        Delegates to :meth:`PipelineLibrary.iter_variable_groups`.

        Yields:
            VariableGroup for each variable group in the project.
        """
        yield from self.library.iter_variable_groups()

    def list_variable_groups(self) -> "list[VariableGroup]":
        """Return all variable groups in the project as a list.

        Returns:
            List of VariableGroup objects.
        """
        return list(self.iter_variable_groups())

    def get_variable_group(self, name: str) -> "VariableGroup":
        """Return a variable group by name.

        Delegates to :meth:`PipelineLibrary.get_variable_group`.

        Args:
            name: Variable group name (case-sensitive).

        Returns:
            VariableGroup wrapping the requested variable group.
        """
        return self.library.get_variable_group(name)

    def get_variable_group_by_id(
        self, variable_group_id: VariableGroupId
    ) -> "VariableGroup":
        """Return a variable group by numeric ID.

        Delegates to :meth:`PipelineLibrary.get_variable_group_by_id`.

        Args:
            variable_group_id: Numeric variable group ID.

        Returns:
            VariableGroup wrapping the requested variable group.
        """
        return self.library.get_variable_group_by_id(variable_group_id)

    def create_variable_group(
        self,
        name: str,
        variables: dict[str, VariableInfo],
        *,
        description: str | None = None,
        var_group_type: str = "Vsts",
        provider_data: Any = None,
    ) -> VariableGroup:
        """Create a new variable group in the project.

        Delegates to :meth:`PipelineLibrary.create_variable_group`.

        Args:
            name: Name for the new variable group.
            variables: Mapping of variable names to VariableInfo values.
            description: Optional description for the variable group.
            var_group_type: Variable group type (default: ``"Vsts"``).
            provider_data: Optional provider data (e.g. key vault config).

        Returns:
            VariableGroup wrapping the newly created variable group.
        """
        return self.library.create_variable_group(
            name,
            variables,
            description=description,
            var_group_type=var_group_type,
            provider_data=provider_data,
        )

    # ------------------------------------------------------------------
    # Classic releases (vsrm.dev.azure.com)
    # ------------------------------------------------------------------

    def iter_releases(
        self,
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
        """Iterate over classic releases, newest first by default.

        Args:
            definition_id: Only releases of this definition.
            status: Only releases with this status.
            top: Page size.
            expand: Sub-resource to include in each release.
            created_by: Only releases created by this identity.
            min_created_time: Only releases created at or after this time.
            max_created_time: Only releases created at or before this time.
            query_order: Sort order.
            search_text: Only releases whose name contains this text.
            source_branch: Only releases built from this source branch.

        Yields:
            ReleaseInfo for each release.
        """
        yield from raw.iter_releases(
            self._project.api_call,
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

    def list_releases(
        self,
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
        """Return classic releases as a list."""
        return list(
            self.iter_releases(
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
        self, release_id: ReleaseId, *, expand: ReleaseExpands | None = None
    ) -> ReleaseInfo:
        """Return one classic release.

        Args:
            release_id: Numeric release id.
            expand: Sub-resource to include (e.g. approvals or tags).

        Returns:
            ReleaseInfo of the release.
        """
        return raw.get_release(self._project.api_call, release_id, expand=expand)

    def delete_release(self, release_id: ReleaseId) -> None:
        """Delete a release (fails while a stage is pending or in progress).

        Args:
            release_id: Numeric release id.
        """
        raw.delete_release(self._project.api_call, release_id)

    def delete_release_definition(self, definition_id: ReleaseDefinitionId) -> None:
        """Delete a release definition (delete its releases first).

        Args:
            definition_id: Numeric release definition id.
        """
        raw.delete_release_definition(self._project.api_call, definition_id)

    def create_release(self, request: ReleaseStartRequest) -> ReleaseInfo:
        """Create a release from a release definition.

        Args:
            request: Release start metadata.

        Returns:
            ReleaseInfo of the new release.
        """
        return raw.post_release(self._project.api_call, request)

    def update_release_environment(
        self,
        release_id: ReleaseId,
        environment_id: ReleaseEnvironmentId,
        request: ReleaseEnvironmentUpdate,
    ) -> ReleaseEnvironmentInfo:
        """Update a release environment (e.g. start a deployment).

        Args:
            release_id: Numeric release id.
            environment_id: Numeric release environment id.
            request: New status and optional comment.

        Returns:
            ReleaseEnvironmentInfo after the update.
        """
        return raw.patch_release_environment(
            self._project.api_call, release_id, environment_id, request
        )

    def iter_release_definitions(
        self,
        *,
        search_text: str | None = None,
        top: int | None = None,
        expand: ReleaseDefinitionExpands | None = None,
        query_order: ReleaseDefinitionQueryOrder | None = None,
        path: str | None = None,
        exact_name_match: bool = False,
    ) -> Iterator[ReleaseDefinitionInfo]:
        """Iterate over classic release definitions.

        Args:
            search_text: Only definitions whose name contains this text.
            top: Page size.
            expand: Sub-resource to include in each definition.
            query_order: Sort order.
            path: Only definitions in this folder path.
            exact_name_match: Match ``search_text`` exactly.

        Yields:
            ReleaseDefinitionInfo for each definition.
        """
        yield from raw.iter_release_definitions(
            self._project.api_call,
            search_text=search_text,
            top=top,
            expand=expand,
            query_order=query_order,
            path=path,
            exact_name_match=exact_name_match,
        )

    def list_release_definitions(
        self,
        *,
        search_text: str | None = None,
        top: int | None = None,
        expand: ReleaseDefinitionExpands | None = None,
        query_order: ReleaseDefinitionQueryOrder | None = None,
        path: str | None = None,
        exact_name_match: bool = False,
    ) -> list[ReleaseDefinitionInfo]:
        """Return classic release definitions as a list."""
        return list(
            self.iter_release_definitions(
                search_text=search_text,
                top=top,
                expand=expand,
                query_order=query_order,
                path=path,
                exact_name_match=exact_name_match,
            )
        )
