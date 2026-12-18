# pyado - Agent Reference

Reference for the pyado package, **generated from the code** by
`scripts/gen_agent_md.py` (do not edit `docs/AGENT.md` by hand; edit the
fragments in `docs/_agent_src/` or the docstrings, then regenerate).  Every
signature, model field and enum value below is read from the installed package,
so it cannot drift.  The prose sections (errors, gotchas) are hand-written.

---

## Package overview

`pyado` provides two layers over the Azure DevOps REST API:

1. **OOP layer** (`pyado.oop`) - resource objects with methods; the recommended
   entry point.  The hierarchy is
   `AzureDevOpsService -> Organization -> Project`, and a project exposes five
   **section objects**: `project.repos` (repositories, pull requests, branches,
   tags), `project.boards` (work items, iterations, areas, teams, test plans),
   `project.pipelines` (builds, pipelines, runs, approvals, environments, agent
   queues, releases, library), `project.search` and `project.settings`.  Pull
   requests live under `Repository`.  Properties are cached on first access;
   call `.refresh()` to drop the cache.
2. **Raw layer** (`pyado.raw`) - one typed function per ADO endpoint.  Each takes
   an `ApiCall` first and returns a Pydantic model (never a dict); request
   bodies are Pydantic models too.  The OOP classes are built on it.

Every OOP class is importable from `pyado.oop` **and** from `pyado`.  `pyado`
also re-exports the raw models and enums that OOP signatures use, but **no raw
function**: call those as `pyado.raw.<name>`.

```python
from pyado.oop import AzureDevOpsService

svc = AzureDevOpsService(org="myorg", pat="<pat>")
proj = svc.org.get_project("MyProject")
repo = proj.repos.get_repository("my-repo")
build = proj.pipelines.get_build(123)
wi = proj.boards.get_work_item(42)
```

Authentication keywords of `AzureDevOpsService`: `org` or `org_url`, then one
of `pat`, `bearer_token`, `azure_credentials` (any azure-identity credential) or
a ready `session`.  Without arguments it reads `AZURE_DEVOPS_ORG` and
`AZURE_DEVOPS_EXT_PAT`.

**See also:** [quick-reference](reference/quick-reference.md) for a one-page summary,
[the guides](guides/index.md) for worked examples.

## The ApiCall object

`ApiCall` is the credential-and-URL object every raw function takes first.
It is a Pydantic model; construct it once and reuse it, because the
underlying `requests.Session` is what is pooled.

| Field | Meaning |
|---|---|
| `url` | An `https://` URL, normally ending in `/_apis`. |
| `session` | A `requests.Session`; default is an unauthenticated one.  Use `pyado.raw.get_session(pat=... \| bearer_token=... \| azure_credentials=...)`. |
| `parameters` | Query parameters merged into every request. |
| `timeout` | Request timeout in seconds (default 10). |

```python
from pyado import raw

session = raw.get_session(pat="<pat>")
project_call = raw.ApiCall(
    session=session, url="https://dev.azure.com/<org>/<project>/_apis"
)
org_call = raw.ApiCall(session=session, url="https://dev.azure.com/<org>/_apis")
```

`build_call(*segments, parameters=None, version=None)` returns a **new**
`ApiCall` with the segments appended and `api-version` set.  The scoped helpers
below (`get_build_api_call`, `get_work_item_api_call`, ...) are thin wrappers
around it.  Path segments are **not** URL-encoded by `build_call`; do not pass
user-controlled text containing `?`, `#` or `/`.  Some services live on another
host (profile, graph, releases, audit); the functions that need them switch the
host themselves (`ApiCall.with_host`).

The project name in a URL is accepted by most routes, but the `distributedtask`
routes (plans, timelines, logs) need the project **UUID**.

Generated from pyado 0.18.0 by `scripts/gen_agent_md.py`: 68 OOP names, 888 raw names, 377 names at the top level.

---

## OOP classes

49 classes.  Every class is importable from `pyado.oop` and from `pyado`.  Navigation back up the hierarchy is free (`build.project`, `pr.repo`, `wi.org`).

### AddFile

A file-add change for use in a push commit.

| Method | Description |
|---|---|
| `.to_git_change() -> GitPushChange` | Return the equivalent `pyado.raw.GitPushChange` model. |

### Agent

An agent within an agent pool.

| Property | Type | Description |
|---|---|---|
| `.info` | `AgentInfo` | Raw agent data. |
| `.id` | `int` | Numeric agent ID. |
| `.name` | `str` | Agent name. |
| `.status` | `str \| None` | Current agent status string (e.g. `"online"`, `"offline"`). |
| `.pool` | `AgentPool` | AgentPool this agent belongs to - zero-cost. |

### AgentJob

A job received by an `AgentSession`.

| Property | Type | Description |
|---|---|---|
| `.request_id` | `int` | Server id of the job request. |

| Method | Description |
|---|---|
| `.renew() -> TaskAgentJobRequest` | Extend the job lock by ten minutes; call this periodically. |
| `.finish(result: JobRequestResult) -> TaskAgentJobRequest` | Report the final result and release the job. |

### AgentMessageEnvelope

A decrypted pool message.

### AgentPool

An Azure DevOps agent pool.

| Property | Type | Description |
|---|---|---|
| `.info` | `AgentPoolInfo` | Pool data captured at construction time. |
| `.id` | `int` | Numeric pool ID. |
| `.name` | `str` | Pool name (e.g. `"Default"`, `"Azure Pipelines"`). |
| `.is_hosted` | `bool` | `True` for Microsoft-hosted pools, `False` for self-hosted. |
| `.org` | `Organization` | Organisation this pool belongs to - zero-cost. |
| `.pool_api_call` | `ApiCall` | Pool-level API call (`distributedtask/pools/{id}`). |

| Method | Description |
|---|---|
| `.register_agent(name: str, key: RSAPrivateKey, *, version: str = '4.268.0', os_description: str = 'pyado agent', labels: list[str] \| None = None, system_capabilities: dict[str, str] \| None = None, user_capabilities: dict[str, str] \| None = None) -> AgentRegistration` | Register a new self-hosted agent in this pool. |
| `.delete_agent(agent_id: int) -> None` | Remove an agent from this pool. |
| `.refresh() -> None` | Discard cached pool info. |
| `.iter_agents() -> Iterator[Agent]` | Iterate over all agents registered in this pool. |
| `.list_agents() -> list[Agent]` | Return all agents in this pool as a list. |

### AgentQueue

A project-scoped agent queue.

| Property | Type | Description |
|---|---|---|
| `.info` | `AgentQueueInfo` | Raw queue data. |
| `.id` | `int` | Numeric queue ID. |
| `.name` | `str` | Queue name (e.g. `"Default"`). |
| `.pool_id` | `int \| None` | ID of the agent pool backing this queue, or None if not available. |
| `.project` | `Project` | Project this queue belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this queue belongs to - zero-cost. |

### AgentSession

An authenticated, open message session of one registered agent.

| Property | Type | Description |
|---|---|---|
| `.session_id` | `UUID` | Server id of the open session. |

| Method | Description |
|---|---|
| `.open(pool: AgentPool, registration: AgentRegistration, key: RSAPrivateKey) -> AgentSession` | Authenticate as the agent and open a message session. |
| `.poll() -> AgentMessageEnvelope \| None` | Wait for one message and acknowledge it. |
| `.iter_messages() -> Iterator[AgentMessageEnvelope]` | Poll forever, yielding every non-empty message. |
| `.iter_jobs() -> Iterator[AgentJob]` | Poll forever, yielding job requests and skipping other messages. |
| `.renew_job(message: AgentJobRequestMessage) -> TaskAgentJobRequest` | Extend the lock of a job by ten minutes. |
| `.finish_job(message: AgentJobRequestMessage, result: JobRequestResult) -> TaskAgentJobRequest` | Report the final result of a job. |
| `.close() -> None` | Close the server-side session (safe to call twice). |

### Area

An Azure DevOps area classification node.

| Property | Type | Description |
|---|---|---|
| `.info` | `ClassificationNode` | Raw node data captured at construction time. |
| `.id` | `int` | Numeric node ID. |
| `.security_token` | `str` | Security token of this node. |
| `.name` | `str` | Node name (e.g. `"Team A"`). |
| `.path` | `str \| None` | Full path as returned by the API (e.g. `"\\\\Proj\\\\Team A"`). |
| `.children` | `list[Area]` | Child area nodes embedded in the API response. |
| `.project` | `Project` | Project this area belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this area belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached area node info. |
| `.update(name: str) -> None` | Rename this area node. |
| `.delete(*, reclassify_to: Area \| None = None) -> None` | Delete this area node. |
| `.create_child(name: str) -> Area` | Create a child area node under this node. |

### AzureDevOpsService

Entry point and central object cache for the pyado OOP API.

| Property | Type | Description |
|---|---|---|
| `.org` | `Organization` | Organisation singleton - always the same object per service instance. |
| `.api_call` | `ApiCall` | Organisation-level API call for direct use with pyado.raw functions. |
| `.oop_api` | `_OopApi` | Package-internal proxy - for use by sibling OOP classes only. |

| Method | Description |
|---|---|
| `.close() -> None` | Close the underlying HTTP session. |
| `.get_pull_request_by_url(url: str, pull_request_id: int \| None = None) -> PullRequest` | Return a PullRequest resolved from a URL. |
| `.get_repository_by_url(url: str) -> Repository` | Return a Repository resolved from its web URL. |
| `.get_work_item_by_url(url: str, work_item_id: int \| None = None) -> WorkItem` | Return a WorkItem resolved from a URL. |
| `.get_build_by_url(url: str, build_id: int \| None = None) -> Build` | Return a Build resolved from a URL. |
| `.refresh() -> None` | Clear all cached objects. |

### Branch

A git branch in an Azure DevOps repository.

| Property | Type | Description |
|---|---|---|
| `.ref` | `GitRef` | Underlying GitRef data. |
| `.name` | `str` | Short branch name (`refs/heads/` prefix stripped). |
| `.full_name` | `str` | Full ref name (e.g. `"refs/heads/main"`). |
| `.commit_id` | `str` | Current HEAD commit SHA of the branch. |
| `.creator` | `str \| None` | Display name of the branch creator, or `None` if ADO omits it. |
| `.repo` | `Repository` | Repository this branch belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.get_commit() -> Commit` | Return the HEAD commit of this branch. |
| `.delete() -> None` | Delete this branch from the repository. |

### Build

An Azure DevOps build resource.

| Property | Type | Description |
|---|---|---|
| `.info` | `BuildDetails` | Build data captured at construction time (or last refresh). |
| `.id` | `int` | Numeric build ID. |
| `.status` | `BuildStatus` | Current build status. |
| `.number` | `str` | Build number string (e.g. `"20240101.1"`). |
| `.result` | `BuildResult \| None` | Build outcome once completed (e.g. `"succeeded"`, `"failed"`). |
| `.source_branch` | `str` | Source branch used for this build (e.g. `"refs/heads/main"`). |
| `.start_time` | `datetime \| None` | UTC datetime when the build started, or `None` if not yet started. |
| `.finish_time` | `datetime \| None` | UTC datetime when the build finished, or `None` if not yet complete. |
| `.queue_time` | `datetime \| None` | UTC datetime when the build was queued, or `None` if not available. |
| `.source_version` | `str` | Commit SHA that triggered this build. |
| `.requested_by` | `str` | Display name of the identity that queued the build. |
| `.requested_for` | `str \| None` | Display name of the identity the build was requested for, or `None`. |
| `.api_call` | `ApiCall` | Build-level API call for direct use with pyado.raw functions. |
| `.project` | `Project` | Project this build belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this build belongs to - zero-cost. |
| `.pipeline` | `Pipeline` | Pipeline definition that produced this build - zero-cost. |
| `.pipeline_run` | `PipelineRun` | The Pipelines v2 view of this build run. |
| `.deleted` | `bool` | Whether the build was deleted (re-read after `delete`). |

| Method | Description |
|---|---|
| `.refresh(expand: BuildExpand \| None = None) -> None` | Discard cached build info. |
| `.update(status: BuildStatus) -> None` | Update the status of this build. |
| `.cancel() -> Build` | Request cancellation of this running build. |
| `.force_cancel() -> Build` | Cancel this build, and complete it if the first request got stuck. |
| `.cancel_run() -> PipelineRunInfo` | Cancel this build via the Pipelines v2 API. |
| `.iter_approvals(state: PipelineApprovalStatus \| None = None) -> Iterator[PipelineApproval]` | Iterate over environment approvals for this build. |
| `.list_approvals(state: PipelineApprovalStatus \| None = None) -> list[PipelineApproval]` | Return environment approvals for this build as a list. |
| `.iter_artifacts() -> Iterator[BuildArtifact]` | Iterate over artifacts published by the build. |
| `.download_artifact(artifact: BuildArtifact) -> bytes \| None` | Download the bytes of a build artifact. |
| `.iter_test_runs(*, include_deleted: bool = False) -> Iterator[TestRun]` | Iterate over the test runs of the build (the Tests tab groups). |
| `.list_test_runs(*, include_deleted: bool = False) -> list[TestRun]` | Return the test runs of this build as a list. |
| `.add_test_run(name: str, *, comment: str \| None = None, state: Literal[<TestRunState.NOT_STARTED: 'NotStarted'>, <TestRunState.IN_PROGRESS: 'InProgress'>] = 'InProgress') -> TestRun` | Create a test run for this build. |
| `.iter_test_results() -> Iterator['TestResult']` | Iterate over the results of all runs, like the flat Tests tab. |
| `.list_test_results() -> list['TestResult']` | Return the results of all runs as a list. |
| `.iter_code_coverage() -> Iterator[CodeCoverage]` | Iterate over the coverage entries (one per flavor/platform pair). |
| `.list_code_coverage() -> list[CodeCoverage]` | Return all coverage entries of this build as a list. |
| `.publish_code_coverage(files: list[FileCoverage], *, label: str = 'line') -> None` | Write the coverage of this build the way the publish task does. |
| `.publish_coverage_report(files: dict[str, bytes]) -> BuildArtifact` | Upload a coverage report folder, so the Code Coverage tab shows it. |
| `.iter_attachments(attachment_type: str) -> Iterator[BuildAttachmentInfo]` | Iterate over the timeline attachments of one type. |
| `.list_attachments(attachment_type: str) -> list[BuildAttachmentInfo]` | Return the timeline attachments of one type as a list. |
| `.iter_summaries() -> Iterator[BuildAttachmentInfo]` | Iterate over the task summaries (cards of the Extensions tab). |
| `.list_summaries() -> list[BuildAttachmentInfo]` | Return all task summaries of this build as a list. |
| `.add_summaries(record_id: UUID, summaries: Mapping[str, str \| bytes]) -> None` | Attach summaries (markdown cards) to a Task or Job record. |
| `.iter_plan_timelines() -> Iterator[PlanTimelineInfo]` | Iterate over the timelines of the build's plan. |
| `.list_plan_timelines() -> list[PlanTimelineInfo]` | Return the timelines of the build's plan as a list. |
| `.add_plan_timeline(timeline_id: UUID \| None = None) -> UUID` | Create an extra timeline in the build's plan. |
| `.iter_container_items(path: str = '') -> Iterator[ContainerItem]` | Iterate over the files and folders of the build's file container. |
| `.list_container_items(path: str = '') -> list[ContainerItem]` | Return the container items below `path` as a list. |
| `.get_container_file(path: str) -> bytes \| None` | Read one file of the build's file container. |
| `.iter_tags() -> Iterator[str]` | Iterate over the tags set on the build. |
| `.add_tag(tag: str) -> None` | Add a tag to the build. |
| `.remove_tag(tag: str) -> None` | Remove a tag from the build. |
| `.iter_timeline_records(timeline_id: UUID \| None = None) -> Iterator[BuildRecordInfo]` | Iterate over the timeline records (stages, jobs, tasks) of the build. |
| `.iter_previous_attempt_records(record: BuildRecordInfo, *, attempt: int \| None = None) -> Iterator[BuildRecordInfo]` | Iterate over the records of an earlier attempt of a retried record. |
| `.list_previous_attempt_records(record: BuildRecordInfo, *, attempt: int \| None = None) -> list[BuildRecordInfo]` | Return `iter_previous_attempt_records` as a list. |
| `.find_task(predicate: Callable[[BuildRecordInfo], bool]) -> BuildRecordInfo \| None` | Return the first timeline record for which *predicate* returns True. |
| `.get_log_text(log_id: int) -> str` | Fetch the plain-text content of a build log. |
| `.iter_logs() -> Iterator[BuildLogInfo]` | Iterate over all log entries for this build. |
| `.get_all_log_text(*, separator: str = '\n') -> str` | Fetch and concatenate the text of every build log. |
| `.iter_work_item_ids(*, top: int = 10000) -> Iterator[int]` | Iterate over work item IDs associated with the build. |
| `.iter_work_items() -> Iterator[WorkItem]` | Iterate over work items associated with the build. |
| `.iter_work_items_between(older_build: Build, *, top: int \| None = None) -> Iterator[WorkItem]` | Iterate over work items in the range (older_build, this build]. |
| `.iter_work_item_ids_between(older_build: Build, *, top: int \| None = None) -> Iterator[int]` | Iterate over work item IDs in the range (older_build, this build]. |
| `.retry() -> Build` | Queue a new build run using the same definition and source branch. |
| `.retry_stage(stage: str, *, force_all_jobs: bool = False) -> None` | Retry one stage of this build (not a new build, see `retry`). |
| `.cancel_stage(stage: str) -> None` | Cancel one stage of this build. |
| `.iter_leases() -> Iterator[BuildRetentionLease]` | Iterate over the retention leases of this build. |
| `.list_leases() -> list[BuildRetentionLease]` | Return the retention leases of this build as a list. |
| `.delete_leases(lease_ids: list[int] \| None = None) -> list[int]` | Delete retention leases of this build. |
| `.delete(*, remove_leases: bool = False) -> None` | Delete this build. |
| `.list_artifacts() -> list[BuildArtifact]` | Return all artifacts for this build as a list. |
| `.list_tags() -> list[str]` | Return all tags for this build as a list. |
| `.list_timeline_records() -> list[BuildRecordInfo]` | Return all timeline records for this build as a list. |
| `.list_logs() -> list[BuildLogInfo]` | Return all log entries for this build as a list. |
| `.list_work_item_ids(*, top: int = 10000) -> list[int]` | Return all work item IDs for this build as a list. |
| `.list_work_items() -> list[WorkItem]` | Return all work items for this build as a list. |
| `.list_work_items_between(older_build: Build, *, top: int \| None = None) -> list[WorkItem]` | Return all work items between two builds as a list. |
| `.list_work_item_ids_between(older_build: Build, *, top: int \| None = None) -> list[int]` | Return all work item IDs between two builds as a list. |

### CodeCoverage

The coverage of one build, as the API returns it.

| Property | Type | Description |
|---|---|---|
| `.build` | `Build` | The build this coverage belongs to - zero-cost. |
| `.flavor` | `str` | Build flavor (configuration); empty when none was given. |
| `.platform` | `str` | Build platform; empty when none was given. |
| `.status` | `str \| None` | Summary status: `completed` while running, `finalized` after. |
| `.stats` | `list[CodeCoverageStats]` | All figures of this entry; the server does not order them. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Re-read this entry (and the summary status) from the API. |
| `.stat(label: str) -> CodeCoverageStats \| None` | Find one figure by label. |
| `.percent(label: str = 'line') -> float \| None` | Covered share of one figure in percent. |

### Commit

An Azure DevOps git commit.

| Property | Type | Description |
|---|---|---|
| `.info` | `GitCommitRef` | Commit data captured at construction time. |
| `.sha` | `str` | Commit SHA (40-character hex string). |
| `.message` | `str \| None` | Commit message; may be truncated for long messages. |
| `.author_name` | `str \| None` | Name of the commit author, or `None` if not present in the API response. |
| `.author_email` | `str \| None` | Email of the commit author, or `None` if not in the API response. |
| `.author_date` | `datetime \| None` | UTC datetime the commit was authored, or `None`. |
| `.committer_name` | `str \| None` | Name of the committer, or `None` if not present in the API response. |
| `.committer_email` | `str \| None` | Email of the committer, or `None` if not present in the API response. |
| `.committer_date` | `datetime \| None` | UTC datetime the commit was applied, or `None`. |
| `.repo` | `Repository` | Repository this commit belongs to - zero-cost. |
| `.project` | `Project` | Project this commit belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this commit belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh(search_criteria: GitCommitSearchCriteria \| None = None) -> None` | Discard cached commit info. |
| `.get_file(path: str) -> str \| None` | Return the content of a file at this commit. |
| `.iter_changes() -> Iterator[GitCommitChange]` | Iterate over files changed by this commit. |
| `.get_pull_request() -> PullRequest \| None` | Return the first active PR whose source branch contains this commit. |
| `.list_statuses() -> list[GitStatus]` | Return the CI statuses attached to this commit. |
| `.list_changes() -> list[GitCommitChange]` | Return all file changes in this commit as a list. |

### Dashboard

An ADO team dashboard.

| Property | Type | Description |
|---|---|---|
| `.id` | `UUID` | Dashboard UUID - always known, no API call. |
| `.name` | `str` | Dashboard name. |
| `.widgets` | `list[WidgetInfo]` | Widget list; fetches the dashboard when it came from a listing. |
| `.info` | `DashboardInfo` | Full dashboard data as returned by the API. |
| `.api_call` | `ApiCall` | Dashboard-level API call for direct use with pyado.raw functions. |
| `.team` | `Team` | Team this dashboard belongs to - zero-cost. |
| `.project` | `Project` | Project this dashboard belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this dashboard belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached dashboard info. |

### DeleteFile

A file-delete change for use in a push commit.

| Method | Description |
|---|---|
| `.to_git_change() -> GitPushChange` | Return the equivalent `pyado.raw.GitPushChange` model. |

### EditFile

A file-edit change for use in a push commit.

| Method | Description |
|---|---|
| `.to_git_change() -> GitPushChange` | Return the equivalent `pyado.raw.GitPushChange` model. |

### Environment

An Azure DevOps pipeline environment.

| Property | Type | Description |
|---|---|---|
| `.info` | `EnvironmentInfo` | Environment data captured at construction time. |
| `.id` | `int` | Numeric environment ID. |
| `.security_token` | `str` | Security token of this environment (`Environments/{project}/{id}`). |
| `.name` | `str` | Environment name (e.g. `"production"`). |
| `.description` | `str` | Environment description. |
| `.api_call` | `ApiCall` | Environment-level API call for direct use with pyado.raw functions. |
| `.project` | `Project` | Project this environment belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this environment belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached environment info. |
| `.delete() -> None` | Delete this environment permanently. |
| `.iter_checks() -> Iterator[EnvironmentCheckInfo]` | Iterate over all check configurations for this environment. |
| `.list_checks() -> list[EnvironmentCheckInfo]` | Return all check configurations for this environment as a list. |
| `.iter_deployments(*, top: int \| None = None) -> Iterator[EnvironmentDeploymentRecord]` | Iterate over deployment records for this environment. |
| `.list_deployments(*, top: int \| None = None) -> list[EnvironmentDeploymentRecord]` | Return deployment records for this environment as a list. |

### Iteration

An Azure DevOps iteration classification node.

| Property | Type | Description |
|---|---|---|
| `.info` | `ClassificationNode` | Raw node data captured at construction time. |
| `.id` | `int` | Numeric node ID. |
| `.security_token` | `str` | Security token of this node. |
| `.name` | `str` | Node name (e.g. `"Sprint 1"`). |
| `.path` | `str \| None` | Full path as returned by the API (e.g. `"\\\\Proj\\\\Sprint 1"`). |
| `.start_date` | `date \| None` | Iteration start date, or `None` if not set. |
| `.finish_date` | `date \| None` | Iteration finish (end) date, or `None` if not set. |
| `.children` | `list[Iteration]` | Child iteration nodes embedded in the API response. |
| `.project` | `Project` | Project this iteration belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this iteration belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached iteration node info. |
| `.update(*, name: str \| None = None, start_date: date \| Unset \| None = 'unset', finish_date: date \| Unset \| None = 'unset') -> None` | Update the name and/or dates of this iteration node. |
| `.delete(*, reclassify_to: Iteration \| None = None) -> None` | Delete this iteration node. |
| `.create_child(name: str) -> Iteration` | Create a child iteration node under this node. |
| `.add_to_team(team: Team) -> None` | Assign this iteration node to a team. |

### LogLines

Collect log lines and render them for one append or one feed call.

| Method | Description |
|---|---|
| `.add(text: str) -> None` | Add a plain line. |
| `.error(text: str) -> None` | Add a red `##[error]` line. |
| `.warning(text: str) -> None` | Add an orange `##[warning]` line. |
| `.section(text: str) -> None` | Add a green `##[section]` line. |
| `.command(text: str) -> None` | Add a blue `##[command]` line. |
| `.group(title: str) -> Generator[None]` | Open a group and always close it, even if the body raises. |
| `.lines() -> list[str]` | Return a copy of the collected lines. |
| `.text() -> str` | Return the lines joined for one log append, ending in a newline. |

### Organization

The Azure DevOps organisation scope.

| Property | Type | Description |
|---|---|---|
| `.name` | `str` | Organisation name (the `{org}` slug in `dev.azure.com/{org}`). |
| `.api_call` | `ApiCall` | Organisation-level API call for direct use with pyado.raw functions. |
| `.root_api_call` | `ApiCall` | Organisation root call *without* the `/_apis` suffix. |
| `.search` | `OrganizationSearch` | Org-wide search (code, work items, wiki, packages). |

| Method | Description |
|---|---|
| `.get_project(name: str, *, lazy: bool = False) -> Project` | Return a wrapper for a project by name, fetching details from the API. |
| `.get_pull_request(pr_id: int) -> PullRequest` | Return a pull request by id without knowing its project. |
| `.iter_projects() -> Iterator[Project]` | Iterate over all projects in the organisation. |
| `.get_connection_data() -> ConnectionData` | Return connection metadata for this organisation. |
| `.get_my_profile() -> UserProfile` | Return the profile of the currently authenticated user. |
| `.iter_my_personal_access_tokens() -> Iterator[PersonalAccessToken]` | Iterate over the personal access tokens of the authenticated user. |
| `.list_my_personal_access_tokens() -> list[PersonalAccessToken]` | Return the personal access tokens of the authenticated user. |
| `.download_url(url: str) -> bytes` | Download an absolute Azure DevOps URL with the service credentials. |
| `.download_url_with_type(url: str) -> DownloadedContent` | Download an Azure DevOps URL and keep the reported media type. |
| `.get_identities(descriptors: list[str], *, strict: bool = False) -> dict[str, IdentityInfo]` | Return identity info for a list of subject descriptors. |
| `.iter_group_members(group_descriptor: str) -> Iterator[str]` | Iterate over the direct members of a group. |
| `.list_group_members(group_descriptor: str) -> list[str]` | Return the direct members of a group as a list. |
| `.get_identities_by_ids(identity_ids: list[str], *, query_membership: IdentityMembership = 'Direct') -> dict[str, IdentityInfo]` | Look up identities by id, with their memberships. |
| `.query_graph_users(query: str) -> list[GraphUser]` | Search users by name, mail address or principal name. |
| `.query_graph_groups(query: str) -> list[GraphGroup]` | Search groups by name. |
| `.resolve_storage_keys(subject_descriptors: list[str]) -> dict[str, str]` | Convert subject descriptors (`aad.`, `vssgp.`) to storage keys. |
| `.resolve_subject_descriptors(storage_keys: list[str]) -> dict[str, str]` | Convert ACL storage keys back to subject descriptors. |
| `.iter_security_namespaces() -> Iterator[SecurityNamespace]` | Iterate over all security namespaces. |
| `.list_security_namespaces() -> list[SecurityNamespace]` | Return all security namespaces as a list. |
| `.get_security_namespace(name_or_id: str) -> SecurityNamespace` | Return a security namespace by name (case-insensitive) or GUID. |
| `.iter_graph_groups() -> Iterator[GraphGroup]` | Iterate over all graph groups in the organisation. |
| `.list_projects() -> list[Project]` | Return all projects in this organisation as a list. |
| `.list_graph_groups() -> list[GraphGroup]` | Return all graph groups in this organisation as a list. |
| `.iter_agent_pools() -> Iterator[AgentPool]` | Iterate over all agent pools in the organisation. |
| `.get_agent_pool(name: str) -> AgentPool` | Return an agent pool by name. |
| `.list_agent_pools() -> list[AgentPool]` | Return all agent pools in the organisation as a list. |
| `.iter_notification_subscriptions() -> Iterator[NotificationSubscription]` | Iterate over all notification subscriptions in this organisation. |
| `.list_notification_subscriptions() -> list[NotificationSubscription]` | Return all notification subscriptions as a list. |
| `.get_notification_subscription(subscription_id: str) -> NotificationSubscription` | Return one notification subscription. |
| `.create_notification_subscription(subscription: NotificationSubscriptionCreate) -> NotificationSubscription` | Create a notification subscription. |
| `.update_notification_subscription(subscription_id: str, update: NotificationSubscriptionUpdate) -> NotificationSubscription` | Change a notification subscription (`None` fields are kept). |
| `.delete_notification_subscription(subscription_id: str) -> None` | Delete a notification subscription. |
| `.iter_hook_subscriptions() -> Iterator[HookSubscriptionInfo]` | Iterate over all service-hooks subscriptions in this organisation. |
| `.list_hook_subscriptions() -> list[HookSubscriptionInfo]` | Return all service-hooks subscriptions as a list. |
| `.get_hook_subscription(subscription_id: UUID) -> HookSubscriptionInfo` | Fetch a single service-hooks subscription by ID. |
| `.create_hook_subscription(request: HookSubscriptionCreateRequest) -> HookSubscriptionInfo` | Create a new service-hooks subscription. |
| `.update_hook_subscription(subscription_id: UUID, request: HookSubscriptionUpdateRequest) -> HookSubscriptionInfo` | Update an existing service-hooks subscription. |
| `.delete_hook_subscription(subscription_id: UUID) -> None` | Delete a service-hooks subscription. |
| `.iter_hook_publishers() -> Iterator[HookPublisherInfo]` | Iterate over all service-hooks publishers in this organisation. |
| `.list_hook_publishers() -> list[HookPublisherInfo]` | Return all service-hooks publishers as a list. |
| `.iter_graph_users() -> Iterator[GraphUser]` | Iterate over all graph users in this organisation. |
| `.list_graph_users() -> list[GraphUser]` | Return all graph users in this organisation as a list. |
| `.get_graph_user(descriptor: str) -> GraphUser` | Return a single graph user by subject descriptor. |
| `.iter_user_entitlements() -> Iterator[UserEntitlement]` | Iterate over all user entitlements in this organisation. |
| `.list_user_entitlements() -> list[UserEntitlement]` | Return all user entitlements as a list. |
| `.add_user_entitlement(request: UserEntitlementCreateRequest) -> UserEntitlement` | Add a user to the organisation with an access level. |
| `.update_user_access_level(user_id: UUID, access_level: AccessLevel) -> UserEntitlement` | Update the access level for an existing user entitlement. |
| `.add_graph_membership(subject_descriptor: str, container_descriptor: str) -> GraphMembership` | Add a user (or group) to a group. |
| `.remove_graph_membership(subject_descriptor: str, container_descriptor: str) -> None` | Remove a user (or group) from a group. |
| `.iter_processes() -> Iterator[Process]` | Iterate over all work process templates in this organisation. |
| `.list_processes() -> list[Process]` | Return all work process templates as a list. |
| `.get_process(process_id: UUID) -> Process` | Return a process template by UUID. |
| `.create_process(request: ProcessCreateRequest) -> Process` | Create a new inherited process template. |
| `.iter_audit_log(*, start_time: datetime \| None = None, end_time: datetime \| None = None, batch_size: int \| None = None, skip_aggregation: bool = False) -> Iterator[AuditLogEntry]` | Iterate over the organisation's audit log. |
| `.list_audit_log(*, start_time: datetime \| None = None, end_time: datetime \| None = None, batch_size: int \| None = None, skip_aggregation: bool = False) -> list[AuditLogEntry]` | Return the audit log entries of a window as a list. |
| `.iter_audit_streams() -> Iterator[AuditStreamInfo]` | Iterate over the organisation's audit streams. |
| `.list_audit_streams() -> list[AuditStreamInfo]` | Return the organisation's audit streams as a list. |
| `.create_audit_stream(request: AuditStreamCreateRequest, *, days_to_backfill: int = 0) -> AuditStreamInfo` | Create an audit stream (needs "Manage audit streams"). |

### OrganizationSearch

Org-wide search via the Azure DevOps Search API.

| Method | Description |
|---|---|
| `.search_code(request: CodeSearchRequest) -> Iterator[CodeSearchResult]` | Search for code across the organisation. |
| `.search_work_items(request: SearchRequest) -> Iterator[WorkItemSearchResult]` | Search for work items across the organisation. |
| `.search_wiki(request: SearchRequest) -> Iterator[WikiSearchResult]` | Search for wiki pages across the organisation. |
| `.search_packages(request: SearchRequest) -> Iterator[PackageSearchResult]` | Search for packages across the organisation. |

### Pipeline

An Azure DevOps pipeline resource (Pipelines v2).

| Property | Type | Description |
|---|---|---|
| `.id` | `int` | Numeric pipeline ID - always known, no API call. |
| `.name` | `str` | Pipeline name - always known, no API call. |
| `.security_token` | `str` | Security token of this pipeline (`{project}/{pipeline id}`). |
| `.info` | `PipelineInfo` | Full pipeline data (lazy-fetched on first access if not supplied). |
| `.api_call` | `ApiCall` | Project-level API call for direct use with pyado.raw functions. |
| `.project` | `Project` | Project this pipeline belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this pipeline belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached pipeline info. |
| `.iter_runs(*, top: int \| None = None) -> Iterator[PipelineRun]` | Iterate over all runs of the pipeline. |
| `.iter_builds(*, status_filter: BuildStatus \| None = None, branch_name: str \| None = None, top: int \| None = None) -> Iterator[Build]` | Iterate over builds for this pipeline via the Build API. |
| `.get_run(run_id: int) -> PipelineRun` | Return a wrapper for a single pipeline run. |
| `.start_run(*, resources: dict[str, Any] \| None = None, variables: dict[str, VariableInfo] \| None = None, template_parameters: dict[str, str] \| None = None, stages_to_skip: list[str] \| None = None) -> PipelineRun` | Trigger a new run of the pipeline. |
| `.preview(*, branch: str \| None = None, template_parameters: dict[str, str] \| None = None, stages_to_skip: list[str] \| None = None) -> str` | Compile the pipeline's YAML without running it. |
| `.delete() -> bool` | Delete this pipeline definition. |
| `.authorize_resource(resource_type: PipelineResourceType, resource_id: str, *, authorized: bool = True) -> PipelineResourcePermissions` | Authorize (or de-authorize) a resource for this pipeline. |
| `.cancel_run(run_id: int) -> PipelineRunInfo` | Request cancellation of an in-progress pipeline run. |
| `.get_latest_run() -> PipelineRun \| None` | Return the most recent pipeline run, or `None` if none exist. |
| `.list_runs(*, top: int \| None = None) -> list[PipelineRun]` | Return all runs for this pipeline as a list. |
| `.list_builds(*, status_filter: BuildStatus \| None = None, branch_name: str \| None = None, top: int \| None = None) -> list[Build]` | Return all builds for this pipeline as a list. |

### PipelineLibrary

The library sub-section of a project's Pipelines section.

| Method | Description |
|---|---|
| `.iter_variable_groups() -> Iterator[VariableGroup]` | Iterate over all variable groups in the project. |
| `.get_variable_group(name: str) -> VariableGroup` | Return a variable group by name. |
| `.get_variable_group_by_id(variable_group_id: int) -> VariableGroup` | Return a variable group by numeric ID. |
| `.create_variable_group(name: str, variables: dict[str, VariableInfo], *, description: str \| None = None, var_group_type: str = 'Vsts', provider_data: Any = None) -> VariableGroup` | Create a new variable group in the project. |
| `.list_variable_groups() -> list[VariableGroup]` | Return all variable groups in the project as a list. |
| `.iter_secure_files() -> Iterator[SecureFile]` | Iterate over all secure files in the project. |
| `.get_secure_file(name: str) -> SecureFile` | Return a secure file by name. |
| `.list_secure_files() -> list[SecureFile]` | Return all secure files in the project as a list. |

### PipelineRun

A single Pipelines v2 run.

| Property | Type | Description |
|---|---|---|
| `.info` | `PipelineRunInfo` | Run data captured at construction time. |
| `.id` | `int` | Numeric run ID. |
| `.status` | `PipelineRunState` | Current run state (e.g. `"inProgress"`, `"completed"`). |
| `.result` | `PipelineRunResult \| None` | Run result once completed (e.g. `"succeeded"`, `"failed"`). |
| `.pipeline` | `Pipeline` | Pipeline this run belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this run belongs to - zero-cost. |
| `.project` | `Project` | Project this run belongs to - zero-cost. |
| `.api_call` | `ApiCall` | Project-level API call for direct use with pyado.raw pipeline functions. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached run info. |
| `.cancel() -> PipelineRun` | Request cancellation of this in-progress run. |
| `.iter_approvals(state: PipelineApprovalStatus \| None = None) -> Iterator[PipelineApproval]` | Iterate over environment approvals for this run. |
| `.list_approvals(state: PipelineApprovalStatus \| None = None) -> list[PipelineApproval]` | Return environment approvals for this run as a list. |

### PolicyConfiguration

An ADO branch policy configuration.

| Property | Type | Description |
|---|---|---|
| `.id` | `int` | Numeric policy configuration ID - always known, no API call. |
| `.type` | `PolicyType` | Policy type definition. |
| `.is_enabled` | `bool` | Whether this policy configuration is enabled. |
| `.is_blocking` | `bool` | Whether this policy blocks completion when violated. |
| `.revision` | `int \| None` | Policy configuration revision number. |
| `.created_by` | `PolicyCreatedBy \| None` | Identity reference of the creator. |
| `.info` | `PolicyConfigurationInfo` | Full policy configuration data as returned by the API. |
| `.api_call` | `ApiCall` | Policy-configuration-level API call for use with raw functions. |
| `.project` | `Project` | Project this configuration belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this configuration belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached policy configuration info. |
| `.update(request: PolicyConfigurationRequest) -> None` | Update this policy configuration with new settings. |
| `.delete() -> None` | Delete this policy configuration from the project. |

### Process

An ADO work process template at organisation scope.

| Property | Type | Description |
|---|---|---|
| `.id` | `UUID` | Process template UUID - always known, no API call. |
| `.name` | `str` | Process template display name. |
| `.description` | `str` | Process template description. |
| `.info` | `ProcessDetail` | Full process data as returned by the API. |
| `.org` | `Organization` | Organisation this process belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached process data. |
| `.update(request: ProcessUpdateRequest) -> None` | Update this process template. |
| `.delete() -> None` | Delete this process template from the organisation. |
| `.create_work_item_type(request: ProcessWorkItemTypeCreateRequest) -> ProcessWITInfo` | Create a work item type in this process. |
| `.update_work_item_type(work_item_type_ref: str, request: ProcessWorkItemTypeUpdateRequest) -> ProcessWITInfo` | Update a work item type in this process. |
| `.delete_work_item_type(work_item_type_ref: str) -> None` | Delete a work item type from this process. |
| `.create_work_item_type_state(work_item_type_ref: str, request: ProcessWorkItemTypeStateCreateRequest) -> ProcessWorkItemState` | Create a state on a work item type in this process. |
| `.update_work_item_type_state(work_item_type_ref: str, state_id: str, request: ProcessWorkItemTypeStateUpdateRequest) -> ProcessWorkItemState` | Update a state on a work item type in this process. |
| `.delete_work_item_type_state(work_item_type_ref: str, state_id: str) -> None` | Delete a state from a work item type in this process. |
| `.add_work_item_type_field(work_item_type_ref: str, request: ProcessWorkItemTypeFieldAddRequest) -> ProcessWorkItemField` | Add a field to a work item type in this process. |
| `.update_work_item_type_field(work_item_type_ref: str, field_ref: str, request: ProcessWorkItemTypeFieldUpdateRequest) -> ProcessWorkItemField` | Update a field on a work item type in this process. |
| `.remove_work_item_type_field(work_item_type_ref: str, field_ref: str) -> None` | Remove a field from a work item type in this process. |
| `.create_work_item_type_rule(work_item_type_ref: str, request: ProcessWorkItemTypeRuleCreateRequest) -> ProcessWorkItemRule` | Create a rule on a work item type in this process. |
| `.update_work_item_type_rule(work_item_type_ref: str, rule_id: str, request: ProcessWorkItemTypeRuleUpdateRequest) -> ProcessWorkItemRule` | Update a rule on a work item type in this process. |
| `.delete_work_item_type_rule(work_item_type_ref: str, rule_id: str) -> None` | Delete a rule from a work item type in this process. |
| `.create_behavior(request: ProcessBehaviorCreateRequest) -> ProcessBehaviorInfo` | Create a behavior in this process. |
| `.update_behavior(behavior_ref: str, request: ProcessBehaviorUpdateRequest) -> ProcessBehaviorInfo` | Update a behavior in this process. |
| `.delete_behavior(behavior_ref: str) -> None` | Delete a behavior from this process. |

### Project

An Azure DevOps project resource.

| Property | Type | Description |
|---|---|---|
| `.name` | `str` | Project name - always known, no API call. |
| `.id` | `UUID` | Project UUID (lazy-fetched if info was not supplied at construction). |
| `.info` | `ProjectInfo` | Project data - lazy-fetched on first access if not given at construction. |
| `.api_call` | `ApiCall` | Project-level API call for direct use with pyado.raw functions. |
| `.service` | `AzureDevOpsService` | The service this project belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this project belongs to - zero-cost. |
| `.repos` | `ProjectRepos` | The Repos section - repositories, pull requests, branches, tags. |
| `.boards` | `ProjectBoards` | The Boards section - work items, iterations, areas, teams. |
| `.pipelines` | `ProjectPipelines` | The Pipelines section - builds, runs, approvals, environments, agents. |
| `.search` | `ProjectSearch` | Project-scoped search (code, work items, wiki, packages). |
| `.settings` | `ProjectSettings` | The Settings section - project-level configuration. |

| Method | Description |
|---|---|
| `.update_info(info: ProjectInfo) -> None` | Replace the cached project info with fresher data. |
| `.refresh() -> None` | Discard cached project info and stale child-scope cache entries. |
| `.iter_teams() -> Iterator[Team]` | Iterate over all teams in this project. |
| `.list_teams() -> list[Team]` | Return all teams in this project as a list. |
| `.get_default_team() -> Team` | Return the default team for this project. |
| `.iter_wikis() -> Iterator[Wiki]` | Iterate over all wikis in this project. |
| `.list_wikis() -> list[Wiki]` | Return all wikis in this project as a list. |
| `.iter_dashboards(team: Team \| None = None) -> Iterator[Dashboard]` | Iterate over all dashboards in this project. |
| `.list_dashboards(team: Team \| None = None) -> list[Dashboard]` | Return dashboards in this project as a list. |
| `.get_dashboard(dashboard_id: UUID, team: Team \| None = None) -> Dashboard` | Return a specific dashboard by ID. |
| `.get_process_info() -> ProcessDetail` | Return process detail for this project's work process template. |

### ProjectBoards

The Boards section of a project.

| Method | Description |
|---|---|
| `.get_work_item(work_item_id: int) -> WorkItem` | Return a wrapper for a specific work item. |
| `.iter_work_items(query: str) -> Iterator[WorkItem]` | Iterate over work items matching a WIQL query. |
| `.create_work_item(ticket_type: str, fields: dict[str, Any], relations: list[WorkItemRelation] \| None = None, *, multiline_fields_format: dict[str, TextFormat] \| None = None) -> WorkItem` | Create a new work item in the project. |
| `.iter_work_items_by_ids(ids: list[int], *, expand: WorkItemExpand \| None = 'relations') -> Iterator[WorkItem]` | Iterate over multiple work items by ID using a single API call. |
| `.list_work_items_by_ids(ids: list[int], *, expand: WorkItemExpand \| None = 'relations') -> list[WorkItem]` | Fetch multiple work items by ID in a single API call. |
| `.list_work_items(query: str) -> list[WorkItem]` | Return all work items matching a WIQL query as a list. |
| `.iter_work_items_by_query_id(query_id: str) -> Iterator[WorkItem]` | Iterate over the work items returned by a saved query. |
| `.list_work_items_by_query_id(query_id: str) -> list[WorkItem]` | Return the work items returned by a saved query as a list. |
| `.send_mail(subject: str, note: str, recipients: list[UUID], *, work_item_ids: list[int] \| None = None, wiql: str \| None = None, fields: list[str] \| None = None, cc: list[UUID] \| None = None) -> None` | Mail a list of work items through the ADO work item mail service. |
| `.get_query_tree(*, depth: int = 2, expand: WorkItemQueryExpand = 'all') -> list[WorkItemQuery]` | Return the root-level query folders for the project. |
| `.get_query_folder(folder_id: str, *, depth: int = 1, expand: WorkItemQueryExpand = 'all') -> WorkItemQuery` | Return a specific query folder by ID. |
| `.get_iteration_node(path: str \| None = None, *, depth: int = 1) -> Iteration` | Return the iteration classification node tree for the project. |
| `.create_iteration(name: str, parent_path: str \| None = None, *, start_date: date \| None = None, finish_date: date \| None = None) -> Iteration` | Create a new iteration node under a parent path. |
| `.iter_team_sprint_iterations(team_name: str, *, timeframe_filter: SprintIterationTimeframe \| None = None) -> Iterator[SprintIterationInfo]` | Iterate over sprint iterations for a team. |
| `.list_team_sprint_iterations(team_name: str, *, timeframe_filter: SprintIterationTimeframe \| None = None) -> list[SprintIterationInfo]` | Return sprint iterations for a team as a list. |
| `.add_team_iteration(team_name: str, iteration_id: UUID) -> None` | Assign an existing iteration node to a team. |
| `.get_area_node(path: str \| None = None, *, depth: int = 1) -> Area` | Return the area classification node tree for the project. |
| `.create_area(name: str, parent_path: str \| None = None) -> Area` | Create a new area node under a parent path. |
| `.list_team_field_values(team_name: str) -> list[TeamFieldValue]` | Return the area-path field configuration for a team. |
| `.get_team_field_settings(team_name: str) -> TeamFieldSettings` | Return the default area path and assigned area paths for a team. |
| `.iter_teams() -> Iterator[Team]` | Iterate over all teams in this project. |
| `.get_team(name: str) -> Team` | Return a specific team by name. |
| `.get_team_by_id(team_id: str) -> Team` | Return a specific team by ID. |
| `.list_teams() -> list[Team]` | Return all teams in the project as a list. |
| `.iter_work_item_types() -> Iterator[WorkItemType]` | Iterate over all work item type definitions in this project. |
| `.list_work_item_types() -> list[WorkItemType]` | Return all work item type definitions in this project as a list. |
| `.get_work_item_type(name: str) -> WorkItemType` | Return a specific work item type by display name. |
| `.iter_work_item_type_categories() -> Iterator[WorkItemTypeCategoryInfo]` | Iterate over work item type category definitions in this project. |
| `.list_work_item_type_categories() -> list[WorkItemTypeCategoryInfo]` | Return all work item type category definitions as a list. |
| `.iter_test_plans(*, owner: str \| None = None, active_only: bool = False) -> Iterator[TestPlanInfo]` | Iterate over the test plans of the project. |
| `.list_test_plans(*, owner: str \| None = None, active_only: bool = False) -> list[TestPlanInfo]` | Return the test plans of the project as a list. |
| `.get_test_plan(plan_id: int) -> TestPlanInfo` | Return one test plan. |
| `.iter_test_suites(plan_id: int, *, as_tree: bool = False) -> Iterator[TestSuiteInfo]` | Iterate over the test suites of a plan. |
| `.list_test_suites(plan_id: int, *, as_tree: bool = False) -> list[TestSuiteInfo]` | Return the test suites of a plan as a list. |
| `.iter_test_cases(plan_id: int, suite_id: int) -> Iterator[TestCaseInfo]` | Iterate over the test cases of a suite. |
| `.list_test_cases(plan_id: int, suite_id: int) -> list[TestCaseInfo]` | Return the test cases of a suite as a list. |
| `.create_test_plan(request: TestPlanCreateRequest) -> TestPlanInfo` | Create a test plan (needs the Test Plans access level). |
| `.delete_test_plan(plan_id: int) -> None` | Delete a test plan together with its suites. |
| `.create_test_suite(plan_id: int, request: TestSuiteCreateRequest) -> TestSuiteInfo` | Create a test suite in a plan. |
| `.delete_test_suite(plan_id: int, suite_id: int) -> None` | Delete a test suite. |
| `.add_test_cases(plan_id: int, suite_id: int, requests: list[TestCaseAddRequest]) -> list[TestCaseInfo]` | Add existing Test Case work items to a static suite. |

### ProjectPipelines

The Pipelines section of a project.

| Property | Type | Description |
|---|---|---|
| `.library` | `PipelineLibrary` | The Pipeline Library sub-section (variable groups, secure files). |

| Method | Description |
|---|---|
| `.iter_pipelines() -> Iterator[Pipeline]` | Iterate over all pipeline definitions in the project. |
| `.create_pipeline(name: str, *, repository: Repository, yaml_path: str, branch: str, folder: str \| None = None, queue: AgentQueue \| None = None, report_build_status: bool = False) -> Pipeline` | Create a YAML pipeline definition. |
| `.get_pipeline(name: str) -> Pipeline` | Return a pipeline by name. |
| `.get_pipeline_by_id(pipeline_id: int) -> Pipeline` | Return a pipeline by numeric ID. |
| `.list_pipelines() -> list[Pipeline]` | Return all pipeline definitions in the project as a list. |
| `.iter_pipeline_definitions(*, name_filter: str \| None = None) -> Iterator[PipelineDefinitionInfo]` | Iterate over pipeline definitions (Build API) in the project. |
| `.list_pipeline_definitions(*, name_filter: str \| None = None) -> list[PipelineDefinitionInfo]` | Return pipeline definitions in the project as a list. |
| `.iter_builds(*, definition_id: int \| None = None, status_filter: BuildStatus \| None = None, branch_name: str \| None = None, top: int \| None = None) -> Iterator[Build]` | Iterate over builds in the project. |
| `.get_build(build_id: int, *, lazy: bool = False) -> Build` | Return a build by numeric ID. |
| `.iter_timeline_records(build_id: int, timeline_id: UUID \| None = None) -> Iterator[BuildRecordInfo]` | Iterate over the timeline records of a build in one request. |
| `.list_timeline_records(build_id: int, timeline_id: UUID \| None = None) -> list[BuildRecordInfo]` | Return the timeline records of a build as a list (one request). |
| `.start_build(pipeline_id: int, *, source_branch: str \| None = None, source_version: str \| None = None, parameters: dict[str, str] \| None = None) -> Build` | Queue a new build run for a pipeline. |
| `.get_build_with_expand(build_id: int, expand: BuildExpand) -> Build` | Return a build with a specific expand mode. |
| `.get_latest_build(pipeline_id: int, *, branch_name: str \| None = None) -> Build \| None` | Return the most recent build for a pipeline, or `None`. |
| `.list_builds(*, definition_id: int \| None = None, status_filter: BuildStatus \| None = None, branch_name: str \| None = None, top: int \| None = None) -> list[Build]` | Return builds in the project as a list. |
| `.iter_runs(pipeline_id: int, *, top: int \| None = None) -> Iterator[PipelineRun]` | Iterate over all runs of a specific pipeline. |
| `.list_runs(pipeline_id: int, *, top: int \| None = None) -> list[PipelineRun]` | Return all runs of a specific pipeline as a list. |
| `.get_run(pipeline_id: int, run_id: int) -> PipelineRun` | Return a specific pipeline run by ID. |
| `.iter_approvals(state: PipelineApprovalStatus \| None = None) -> Iterator[PipelineApproval]` | Iterate over pipeline environment approvals in the project. |
| `.approve(approval_id: str, *, comment: str = '') -> None` | Approve a pending pipeline environment approval. |
| `.reject(approval_id: str, *, comment: str = '') -> None` | Reject a pending pipeline environment approval. |
| `.list_approvals(state: PipelineApprovalStatus \| None = None) -> list[PipelineApproval]` | Return pipeline environment approvals as a list. |
| `.iter_environments() -> Iterator[Environment]` | Iterate over all pipeline environments in the project. |
| `.create_environment(name: str, *, description: str \| None = None) -> Environment` | Create a pipeline environment. |
| `.get_environment_by_id(environment_id: int) -> Environment` | Return a pipeline environment by numeric ID. |
| `.get_environment(name: str) -> Environment` | Return a pipeline environment by name. |
| `.list_environments() -> list[Environment]` | Return all pipeline environments in the project as a list. |
| `.iter_agent_queues() -> Iterator[AgentQueue]` | Iterate over all agent queues in the project. |
| `.get_agent_queue(name: str) -> AgentQueue` | Return an agent queue by name. |
| `.get_agent_queue_by_id(queue_id: int) -> AgentQueue` | Return an agent queue by numeric ID. |
| `.list_agent_queues() -> list[AgentQueue]` | Return all agent queues in the project as a list. |
| `.iter_service_endpoints() -> Iterator[ServiceEndpoint]` | Iterate over all service connections in the project. |
| `.get_service_endpoint(name: str) -> ServiceEndpoint` | Return a service connection by name. |
| `.get_service_endpoint_by_id(endpoint_id: UUID) -> ServiceEndpoint` | Return a service connection by UUID. |
| `.create_service_endpoint(request: ServiceEndpointCreateRequest) -> ServiceEndpoint` | Create a new service connection in the project. |
| `.list_service_endpoints() -> list[ServiceEndpoint]` | Return all service connections in the project as a list. |
| `.iter_task_groups() -> Iterator[TaskGroup]` | Iterate over all task groups in the project. |
| `.get_task_group(name: str) -> TaskGroup` | Return a task group by name. |
| `.get_task_group_by_id(task_group_id: UUID) -> TaskGroup` | Return a task group by UUID. |
| `.create_task_group(request: TaskGroupCreateRequest) -> TaskGroup` | Create a new task group in the project. |
| `.list_task_groups() -> list[TaskGroup]` | Return all task groups in the project as a list. |
| `.get_build_details(build_id: int, *, expand: BuildExpand \| None = None) -> BuildDetails` | Return raw BuildDetails for a build ID. |
| `.iter_variable_groups() -> Iterator[VariableGroup]` | Iterate over all variable groups in the project. |
| `.list_variable_groups() -> list[VariableGroup]` | Return all variable groups in the project as a list. |
| `.get_variable_group(name: str) -> VariableGroup` | Return a variable group by name. |
| `.get_variable_group_by_id(variable_group_id: int) -> VariableGroup` | Return a variable group by numeric ID. |
| `.create_variable_group(name: str, variables: dict[str, VariableInfo], *, description: str \| None = None, var_group_type: str = 'Vsts', provider_data: Any = None) -> VariableGroup` | Create a new variable group in the project. |
| `.iter_releases(*, definition_id: int \| None = None, status: ReleaseStatus \| None = None, top: int \| None = None, expand: ReleaseExpands \| None = None, created_by: str \| None = None, min_created_time: datetime \| None = None, max_created_time: datetime \| None = None, query_order: ReleaseQueryOrder \| None = None, search_text: str \| None = None, source_branch: str \| None = None) -> Iterator[ReleaseInfo]` | Iterate over classic releases, newest first by default. |
| `.list_releases(*, definition_id: int \| None = None, status: ReleaseStatus \| None = None, top: int \| None = None, expand: ReleaseExpands \| None = None, created_by: str \| None = None, min_created_time: datetime \| None = None, max_created_time: datetime \| None = None, query_order: ReleaseQueryOrder \| None = None, search_text: str \| None = None, source_branch: str \| None = None) -> list[ReleaseInfo]` | Return classic releases as a list. |
| `.get_release(release_id: int, *, expand: ReleaseExpands \| None = None) -> ReleaseInfo` | Return one classic release. |
| `.delete_release(release_id: int) -> None` | Delete a release (fails while a stage is pending or in progress). |
| `.delete_release_definition(definition_id: int) -> None` | Delete a release definition (delete its releases first). |
| `.create_release(request: ReleaseStartRequest) -> ReleaseInfo` | Create a release from a release definition. |
| `.update_release_environment(release_id: int, environment_id: int, request: ReleaseEnvironmentUpdate) -> ReleaseEnvironmentInfo` | Update a release environment (e.g. start a deployment). |
| `.iter_release_definitions(*, search_text: str \| None = None, top: int \| None = None, expand: ReleaseDefinitionExpands \| None = None, query_order: ReleaseDefinitionQueryOrder \| None = None, path: str \| None = None, exact_name_match: bool = False) -> Iterator[ReleaseDefinitionInfo]` | Iterate over classic release definitions. |
| `.list_release_definitions(*, search_text: str \| None = None, top: int \| None = None, expand: ReleaseDefinitionExpands \| None = None, query_order: ReleaseDefinitionQueryOrder \| None = None, path: str \| None = None, exact_name_match: bool = False) -> list[ReleaseDefinitionInfo]` | Return classic release definitions as a list. |

### ProjectRepos

The Repos section of a project.

| Method | Description |
|---|---|
| `.iter_repositories() -> Iterator[Repository]` | Iterate over all repositories in the project. |
| `.get_repository(name: str) -> Repository` | Return a wrapper for a repository by name. |
| `.get_repository_by_id(repo_id: UUID) -> Repository` | Return a wrapper for a repository by UUID. |
| `.list_repositories() -> list[Repository]` | Return all repositories in the project as a list. |
| `.iter_pull_requests(status: PullRequestStatus \| None = None, *, criteria: PullRequestSearchCriteria \| None = None, expand: str \| None = None) -> Iterator[PullRequest]` | Iterate over pull requests across all repositories in the project. |
| `.iter_active_prs(*, expand: str \| None = None) -> Iterator[PullRequest]` | Iterate over all active pull requests in the project. |
| `.get_pull_request(pr_id: int, repo_id: UUID \| None = None) -> PullRequest` | Return a PR wrapper by ID. |
| `.wrap_pull_request(info: PullRequestResponse) -> PullRequest` | Wrap an already-fetched pull request without another PR request. |
| `.list_pull_requests(status: PullRequestStatus \| None = None, *, criteria: PullRequestSearchCriteria \| None = None, expand: str \| None = None) -> list[PullRequest]` | Return all pull requests in the project as a list. |
| `.list_active_prs(*, expand: str \| None = None) -> list[PullRequest]` | Return all active pull requests in the project as a list. |
| `.iter_branches(repo_name: str) -> Iterator[Branch]` | Iterate over branches in a named repository. |
| `.list_branches(repo_name: str) -> list[Branch]` | Return all branches in a named repository as a list. |
| `.iter_git_tags(repo_name: str) -> Iterator[Tag]` | Iterate over git tags in a named repository. |
| `.list_git_tags(repo_name: str) -> list[Tag]` | Return all git tags in a named repository as a list. |

### ProjectSearch

Project-scoped search via the Azure DevOps Search API.

| Method | Description |
|---|---|
| `.search_code(request: CodeSearchRequest) -> Iterator[CodeSearchResult]` | Search for code within this project. |
| `.search_work_items(request: SearchRequest) -> Iterator[WorkItemSearchResult]` | Search for work items within this project. |
| `.search_wiki(request: SearchRequest) -> Iterator[WikiSearchResult]` | Search for wiki pages within this project. |
| `.search_packages(request: SearchRequest) -> Iterator[PackageSearchResult]` | Search for packages within this project. |

### ProjectSettings

The Settings section of a project.

| Method | Description |
|---|---|
| `.get_project_info() -> ProjectInfo` | Return the raw project information record. |
| `.iter_policy_configurations() -> Iterator[PolicyConfiguration]` | Iterate over all branch policy configurations in this project. |
| `.list_policy_configurations() -> list[PolicyConfiguration]` | Return all branch policy configurations as a list. |
| `.get_policy_configuration(config_id: int) -> PolicyConfiguration` | Return a specific branch policy configuration by numeric ID. |
| `.create_policy_configuration(request: PolicyConfigurationRequest) -> PolicyConfiguration` | Create a new branch policy configuration in this project. |
| `.iter_policy_types() -> Iterator[PolicyType]` | Iterate over all available policy types in this project. |
| `.list_policy_types() -> list[PolicyType]` | Return all available policy types in this project as a list. |
| `.get_policy_type(type_id: UUID) -> PolicyType` | Return a specific policy type by UUID. |
| `.get_process_info() -> ProcessDetail` | Return the process template for this project. |

### PullRequest

An Azure DevOps pull request resource.

| Property | Type | Description |
|---|---|---|
| `.info` | `PullRequestListItem \| PullRequestResponse` | PR data captured at construction time (or last refresh). |
| `.details` | `PullRequestResponse` | Full pull request data (`completion_options`, `is_draft`, ...). |
| `.id` | `int` | Numeric pull request ID. |
| `.title` | `str \| None` | Pull request title. |
| `.status` | `PullRequestStatus \| None` | Pull request lifecycle status (e.g. `"active"`, `"completed"`). |
| `.source_branch` | `str \| None` | Source ref name (e.g. `"refs/heads/feature/my-branch"`). |
| `.target_branch` | `str \| None` | Target ref name (e.g. `"refs/heads/main"`). |
| `.description` | `str \| None` | Pull request description body, or `None` if not set. |
| `.created_by` | `str \| None` | Display name of the user who created the PR, or `None`. |
| `.api_call` | `ApiCall` | PR-level API call for direct use with pyado.raw functions. |
| `.repo` | `Repository` | Repository this pull request belongs to - zero-cost. |
| `.web_url` | `str` | Browser URL of this pull request. |
| `.project` | `Project` | Project this pull request belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this pull request belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.iter_policy_evaluations() -> Iterator[PolicyEvaluation]` | Iterate over the branch-policy evaluations of this pull request. |
| `.list_policy_evaluations() -> list[PolicyEvaluation]` | Return the branch-policy evaluations of this pull request. |
| `.refresh(expand: str \| None = None) -> None` | Discard cached pull request info. |
| `.link_work_item(work_item: WorkItem, *, comment: str \| None = None) -> None` | Link this pull request to a work item via an ArtifactLink relation. |
| `.iter_tags() -> Iterator[str]` | Iterate over the tag names set on the pull request. |
| `.iter_tag_details() -> Iterator[PullRequestLabel]` | Iterate over full tag objects for all tags set on the pull request. |
| `.list_tag_details() -> list[PullRequestLabel]` | Return full tag objects for all tags set on the pull request. |
| `.add_tag(name: str) -> None` | Add a tag to the pull request. |
| `.remove_tag(name: str) -> None` | Remove a tag from the pull request. |
| `.sync_tags(desired: set[str]) -> None` | Synchronise the PR tags to match *desired*. |
| `.iter_threads() -> Iterator[PullRequestThreadResponse]` | Iterate over all review threads on the pull request. |
| `.add_thread(content: str, *, file_path: str \| None = None, line: int \| None = None, status: PullRequestThreadStatus = 'active') -> PullRequestThreadResponse` | Create a new review thread on the pull request. |
| `.reply_to_thread(thread_id: int, content: str, *, parent_comment_id: int = 1) -> PullRequestThreadCommentResponse` | Add a reply to an existing review thread. |
| `.update_comment(thread_id: int, content: str, *, comment_id: int = 1) -> PullRequestThreadCommentResponse` | Replace the text of an existing comment in a review thread. |
| `.list_reviewers() -> list[PullRequestReviewer]` | Return all reviewers on the pull request. |
| `.add_reviewer(reviewer_id: str, *, is_required: bool = False, is_reapprove: bool = False) -> None` | Add or update a reviewer on the pull request. |
| `.remove_reviewer(reviewer_id: str) -> None` | Remove a reviewer from the pull request. |
| `.vote(reviewer_id: str, vote: PullRequestVote, *, is_reapprove: bool = False) -> None` | Cast a reviewer vote on the pull request. |
| `.update(*, title: str \| None = None, description: str \| None = None, status: PullRequestStatus \| None = None, is_draft: bool \| None = None) -> None` | Update pull request metadata. |
| `.complete(last_merge_source_commit: str, *, completion_options: PullRequestCompletionOptions \| None = None) -> None` | Complete (merge) the pull request. |
| `.abandon() -> None` | Abandon the pull request. |
| `.restart_merge() -> None` | Trigger a new merge attempt to re-check for merge conflicts. |
| `.set_work_item_refs(work_item_ids: list[int]) -> None` | Set the work items visible on the pull request page. |
| `.add_work_item_ref(wi_id: int) -> None` | Add a single work item to the pull request's work item refs. |
| `.set_status(state: PullRequestStatusState, context_name: str, *, description: str \| None = None, iteration_id: int = 1, target_url: str \| None = None, genre: str \| None = None) -> None` | Post a status check result on the pull request. |
| `.iter_commits() -> Iterator[Commit]` | Iterate over commits included in the pull request. |
| `.iter_work_item_ids(*, top: int = 10000) -> Iterator[int]` | Iterate over work item IDs linked to the pull request. |
| `.iter_work_items() -> Iterator[WorkItem]` | Iterate over work items linked to the pull request. |
| `.iter_iterations() -> Iterator[PullRequestIterationRecord]` | Iterate over the push iterations of this pull request. |
| `.iter_iteration_changes(iteration_id: int) -> Iterator[PullRequestIterationChange]` | Iterate over the file changes of an iteration, page by page. |
| `.get_iteration_changes(iteration_id: int) -> list[PullRequestIterationChange]` | Return the file changes introduced by a specific PR iteration. |
| `.iter_files_changed() -> Iterator[PullRequestIterationChange]` | Iterate over files changed in this pull request. |
| `.enable_auto_complete(identity_id: str \| None = None, *, completion_options: PullRequestCompletionOptions \| None = None) -> None` | Enable auto-complete on the pull request. |
| `.disable_auto_complete() -> None` | Disable auto-complete on the pull request. |
| `.update_thread_status(thread_id: int, status: PullRequestThreadStatus) -> PullRequestThreadResponse` | Update the status of an existing review thread. |
| `.get_thread(thread_id: int) -> PullRequestThreadResponse` | Return a single review thread by ID. |
| `.iter_statuses() -> Iterator[PullRequestStatusInfo]` | Iterate over status checks posted on this pull request. |
| `.list_tags() -> list[str]` | Return all tag names set on this pull request as a list. |
| `.list_threads() -> list[PullRequestThreadResponse]` | Return all review threads on this pull request as a list. |
| `.list_commits() -> list[Commit]` | Return all commits in this pull request as a list. |
| `.list_work_item_ids(*, top: int = 10000) -> list[int]` | Return all linked work item IDs as a list. |
| `.list_work_items() -> list[WorkItem]` | Return all linked work items as a list. |
| `.list_iterations() -> list[PullRequestIterationRecord]` | Return all iterations for this pull request as a list. |
| `.list_files_changed() -> list[PullRequestIterationChange]` | Return all files changed in this pull request as a list. |
| `.list_statuses() -> list[PullRequestStatusInfo]` | Return all status checks on this pull request as a list. |

### RenameFile

A file-rename change for use in a push commit.

| Method | Description |
|---|---|
| `.to_git_change() -> GitPushChange` | Return the equivalent `pyado.raw.GitPushChange` model. |

### Repository

An Azure DevOps Git repository resource.

| Property | Type | Description |
|---|---|---|
| `.info` | `RepositoryInfo` | Repository data captured at construction time (or last refresh). |
| `.id` | `UUID` | Repository UUID. |
| `.security_token` | `str` | Security token of this repository (`repoV2/{project}/{repo}`). |
| `.name` | `str` | Repository name. |
| `.default_branch` | `str \| None` | Default branch name (e.g. `"refs/heads/main"`), or `None` if unset. |
| `.web_url` | `Annotated[HttpUrl, UrlConstraints(max_length=2048, allowed_schemes=['https'], host_required=None, default_host=None, default_port=None, default_path=None, preserve_empty_path=None)]` | Web URL of the repository in the ADO portal. |
| `.api_call` | `ApiCall` | Repository-level API call for direct use with pyado.raw functions. |
| `.project` | `Project` | Project this repository belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this repository belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.update_info(info: RepositoryInfo) -> None` | Replace the cached repository info with fresher data. |
| `.refresh() -> None` | Discard cached repository info. |
| `.get_pull_request(pull_request_id: int) -> PullRequest` | Return a wrapper for a specific pull request. |
| `.iter_pull_requests(status: PullRequestStatus \| None = None, *, criteria: PullRequestSearchCriteria \| None = None, expand: str \| None = None) -> Iterator[PullRequest]` | Iterate over pull requests in this repository. |
| `.create_pull_request(title: str, source_branch: str, target_branch: str, *, description: str \| None = None, completion_options: PullRequestCompletionOptions \| None = None) -> PullRequest` | Create a new pull request in this repository. |
| `.get_file_by_branch(path: str, branch: str \| None = None) -> str \| None` | Return the content of a file from the tip of a branch. |
| `.get_file_by_commit(path: str, commit: str) -> str \| None` | Return the content of a file at a specific commit. |
| `.get_file_bytes_by_branch(path: str, branch: str \| None = None) -> bytes \| None` | Return the raw bytes of a file from the tip of a branch. |
| `.get_file_bytes_by_commit(path: str, commit: str) -> bytes \| None` | Return the raw bytes of a file at a specific commit. |
| `.iter_refs(name_filter: str \| None = None, name_contains: str \| None = None) -> Iterator[GitRef]` | Iterate over git refs in the repository. |
| `.iter_branches() -> Iterator[Branch]` | Iterate over all branches (`refs/heads/…`) in the repository. |
| `.create_branch(name: str, from_commit: str) -> None` | Create a new branch pointing at an existing commit. |
| `.get_branch_head(name: str) -> str` | Return the current HEAD commit SHA of a branch. |
| `.is_ancestor(ancestor_commit: str, descendant_commit: str) -> bool` | Report whether one commit is a (non-strict) git ancestor of another. |
| `.check_branch_exists(name: str) -> bool` | Return True if the branch exists in this repository. |
| `.delete_branch(name: str, current_commit: str \| None = None) -> None` | Delete a branch from the repository. |
| `.iter_git_tags() -> Iterator[Tag]` | Iterate over all git tags in the repository. |
| `.create_git_tag(name: str, commit_id: str) -> None` | Create a lightweight tag pointing at an existing commit. |
| `.delete_git_tag(name: str, commit_id: str) -> None` | Delete a git tag from the repository. |
| `.create_annotated_tag(name: str, message: str, commit_sha: str) -> AnnotatedTagInfo` | Create an annotated tag in this repository. |
| `.get_last_commit_touching_file(path: str, before_commit: str) -> str` | Return the most recent commit that touched a file at or before a commit. |
| `.iter_commit_diff(base_commit: str, target_commit: str) -> Iterator[GitCommitChange]` | Iterate over file changes between two commits. |
| `.iter_commits(*, item_path: str \| None = None, top: int \| None = None, branch: str \| None = None) -> Iterator[Commit]` | Iterate over commits in the repository. |
| `.get_commit(sha: str) -> Commit` | Return a wrapper for a specific commit. |
| `.get_default_branch_commit() -> Commit` | Return the HEAD commit of the default branch. |
| `.list_acl() -> list[AccessControlList]` | Return the access control lists for this repository. |
| `.make_ref_update(branch: str) -> GitPushRefUpdate` | Return a ref-update entry for a branch, fetching its current SHA. |
| `.commit(branch: str \| None, message: str, changes: list[AddFile \| EditFile \| DeleteFile \| RenameFile], current_commit: str \| None = None) -> GitPushResult` | Push a single commit to an existing branch. |
| `.commit_file_delete(branch: str, path: str, message: str) -> GitPushResult` | Delete a file from a branch in a single commit. |
| `.commit_file_rename(branch: str, old_path: str, new_path: str, message: str) -> GitPushResult` | Rename (move) a file on a branch in a single commit. |
| `.push_commits(ref_updates: list[GitPushRefUpdate], commits: list[GitPushCommit]) -> GitPushResult` | Push one or more commits to the repository. |
| `.iter_items(scope_path: str = '/', *, branch: str \| None = None, recursion_level: RecursionLevel = 'oneLevel') -> Iterator[GitItem]` | Iterate over files and folders at *scope_path*. |
| `.list_items(scope_path: str = '/', *, branch: str \| None = None, recursion_level: RecursionLevel = 'oneLevel') -> list[GitItem]` | Return all items at *scope_path* as a list. |
| `.iter_items_by_commit(scope_path: str = '/', *, commit: str, recursion_level: RecursionLevel = 'oneLevel') -> Iterator[GitItem]` | Iterate over files and folders at *scope_path* at a specific commit. |
| `.list_items_by_commit(scope_path: str = '/', *, commit: str, recursion_level: RecursionLevel = 'oneLevel') -> list[GitItem]` | Return items at *scope_path* at a specific commit as a list. |
| `.iter_items_by_tag(scope_path: str = '/', *, tag: str, recursion_level: RecursionLevel = 'oneLevel') -> Iterator[GitItem]` | Iterate over files and folders at *scope_path* at a tagged version. |
| `.list_items_by_tag(scope_path: str = '/', *, tag: str, recursion_level: RecursionLevel = 'oneLevel') -> list[GitItem]` | Return items at *scope_path* at a tagged version as a list. |
| `.iter_items_by_ref(scope_path: str = '/', *, ref: str, recursion_level: RecursionLevel = 'oneLevel') -> Iterator[GitItem]` | Iterate over files and folders at *scope_path* at an arbitrary ref. |
| `.list_items_by_ref(scope_path: str = '/', *, ref: str, recursion_level: RecursionLevel = 'oneLevel') -> list[GitItem]` | Return items at *scope_path* at an arbitrary ref as a list. |
| `.get_item_by_branch(path: str, branch: str \| None = None) -> GitItem \| None` | Return metadata for a single file at the tip of a branch, or None. |
| `.get_item_by_commit(path: str, commit: str) -> GitItem \| None` | Return metadata for a single file at a specific commit, or None. |
| `.get_item_by_tag(path: str, tag: str) -> GitItem \| None` | Return metadata for a single file at a tagged version, or None. |
| `.get_item_by_ref(path: str, ref: str) -> GitItem \| None` | Return metadata for a single file at an arbitrary ref, or None. |
| `.check_file_exists_by_branch(path: str, branch: str \| None = None) -> bool` | Return True if a file exists at the tip of a branch. |
| `.check_file_exists_by_commit(path: str, commit: str) -> bool` | Return True if a file exists at a specific commit. |
| `.check_file_exists_by_tag(path: str, tag: str) -> bool` | Return True if a file exists at a tagged version. |
| `.check_file_exists_by_ref(path: str, ref: str) -> bool` | Return True if a file exists at an arbitrary ref. |
| `.commit_file_upsert(branch: str \| None, path: str, content: str, message: str, current_commit: str \| None = None) -> GitPushResult` | Create or update a single file on a branch in one commit. |
| `.get_statistics(branch: str) -> BranchStatistics` | Return ahead/behind commit counts for a branch. |
| `.get_pr_for_commit(sha: str) -> PullRequest \| None` | Return the first active PR whose source branch contains *sha*, or `None`. |
| `.get_pr_for_branch(source_branch: str) -> PullRequest \| None` | Return the first active PR for the given source branch, or `None`. |
| `.list_pull_requests(status: PullRequestStatus \| None = None, *, criteria: PullRequestSearchCriteria \| None = None, expand: str \| None = None) -> list[PullRequest]` | Return all pull requests in this repository as a list. |
| `.list_refs(name_filter: str \| None = None, name_contains: str \| None = None) -> list[GitRef]` | Return all refs matching the filter as a list. |
| `.list_branches() -> list[Branch]` | Return all branches in this repository as a list. |
| `.list_git_tags() -> list[Tag]` | Return all git tags in this repository as a list. |
| `.list_commit_diff(base_commit: str, target_commit: str) -> list[GitCommitChange]` | Return all file changes between two commits as a list. |
| `.list_commits(*, item_path: str \| None = None, top: int \| None = None, branch: str \| None = None) -> list[Commit]` | Return all commits matching the given criteria as a list. |
| `.iter_commits_by_commit(commit: str, *, item_path: str \| None = None, top: int \| None = None) -> Iterator[Commit]` | Iterate over commits reachable from a specific commit. |
| `.list_commits_by_commit(commit: str, *, item_path: str \| None = None, top: int \| None = None) -> list[Commit]` | Return commits reachable from a specific commit as a list. |
| `.iter_commits_by_tag(tag: str, *, item_path: str \| None = None, top: int \| None = None) -> Iterator[Commit]` | Iterate over commits reachable from a tagged version. |
| `.list_commits_by_tag(tag: str, *, item_path: str \| None = None, top: int \| None = None) -> list[Commit]` | Return commits reachable from a tagged version as a list. |
| `.start_merge(source: str, target: str, *, comment: str \| None = None) -> GitMergeResponse` | Queue a merge of two commits and return immediately. |
| `.get_merge_status(merge_operation_id: int) -> GitMergeResponse` | Return the current status of a queued merge operation. |
| `.merge(source: str, target: str, *, comment: str \| None = None, timeout: float = 10.0, poll_interval: float = 0.5) -> GitMergeResponse` | Queue a merge of two commits and wait for its terminal status. |
| `.check_merge_feasible(source: str, target: str, *, timeout: float = 10.0, poll_interval: float = 0.5) -> bool` | Return True if *source* can be merged into *target* without conflicts. |
| `.start_cherry_pick(onto: str, new_branch: str, *, commits: list[str] \| None = None, pull_request_id: int \| None = None) -> GitCherryPickResponse` | Queue a cherry-pick and return immediately. |
| `.get_cherry_pick_status(cherry_pick_id: int) -> GitCherryPickResponse` | Return the current status of a queued cherry-pick operation. |
| `.cherry_pick(onto: str, new_branch: str, *, commits: list[str] \| None = None, pull_request_id: int \| None = None, timeout: float = 30.0, poll_interval: float = 0.5) -> GitCherryPickResponse` | Cherry-pick and wait until the operation has finished. |
| `.start_revert(onto: str, new_branch: str, *, commits: list[str] \| None = None, pull_request_id: int \| None = None) -> GitRevertResponse` | Queue a revert and return immediately. |
| `.get_revert_status(revert_id: int) -> GitRevertResponse` | Return the current status of a queued revert operation. |
| `.revert(onto: str, new_branch: str, *, commits: list[str] \| None = None, pull_request_id: int \| None = None, timeout: float = 30.0, poll_interval: float = 0.5) -> GitRevertResponse` | Revert and wait until the operation has finished. |

### SecureFile

An Azure DevOps secure file resource.

| Property | Type | Description |
|---|---|---|
| `.info` | `SecureFileInfo` | Secure file data captured at construction time. |
| `.id` | `UUID` | UUID of the secure file. |
| `.name` | `str` | Secure file name. |
| `.api_call` | `ApiCall` | Secure-file-level API call for direct use with pyado.raw functions. |
| `.project` | `Project` | Project this secure file belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this secure file belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached secure file info. |
| `.delete() -> None` | Delete this secure file from the project. |

### SecurityNamespace

A security namespace (`Git Repositories`, `Build`, `CSS` ...).

| Property | Type | Description |
|---|---|---|
| `.info` | `SecurityNamespaceInfo` | Namespace data as returned by the API. |
| `.id` | `str` | Namespace GUID. |
| `.name` | `str` | Namespace name. |
| `.actions` | `dict[str, int]` | Permission name -> bit value. |
| `.org` | `Organization` | Organisation this namespace belongs to. |

| Method | Description |
|---|---|
| `.get_acl(token: str, *, include_extended_info: bool = False) -> NamespaceAcl \| None` | Return the ACL stored at *token*, including `inheritPermissions`. |
| `.set_acl(token: str, aces: list[AceEntry], *, inherit_permissions: bool = True) -> None` | Replace all ACEs at *token* (see `pyado.raw.post_namespace_acl`). |
| `.delete_acl(token: str) -> None` | Delete the ACL stored at *token*. |

### ServiceEndpoint

An ADO service connection.

| Property | Type | Description |
|---|---|---|
| `.id` | `UUID` | Service endpoint UUID - always known, no API call. |
| `.name` | `str` | Service endpoint name. |
| `.type` | `str` | Service endpoint type (e.g. `"github"`, `"azurerm"`). |
| `.url` | `str` | Service endpoint target URL. |
| `.is_ready` | `bool` | Whether the service endpoint is ready for use. |
| `.is_shared` | `bool` | Whether the service endpoint is shared across projects. |
| `.authorization_scheme` | `str \| None` | Authorization scheme (e.g. `"Token"`, `"UsernamePassword"`). |
| `.info` | `ServiceEndpointInfo` | Full service endpoint data as returned by the API. |
| `.project` | `Project` | Project this service endpoint belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this service endpoint belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached service endpoint info. |
| `.update(request: ServiceEndpointUpdateRequest) -> None` | Update this service endpoint. |
| `.delete() -> None` | Delete this service endpoint from the current project. |
| `.share(project_references: list[ServiceEndpointProjectReference]) -> None` | Share this service endpoint with additional projects. |

### Tag

A git tag in an Azure DevOps repository.

| Property | Type | Description |
|---|---|---|
| `.ref` | `GitRef` | Underlying GitRef data. |
| `.name` | `str` | Short tag name (`refs/tags/` prefix stripped). |
| `.full_name` | `str` | Full ref name (e.g. `"refs/tags/v1.0"`). |
| `.commit_id` | `str` | Commit SHA the tag points at. |
| `.repo` | `Repository` | Repository this tag belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.get_commit() -> Commit` | Return the commit this tag points at. |
| `.get_annotated_info() -> AnnotatedTagInfo \| None` | Return the annotated tag metadata, or `None` for lightweight tags. |
| `.delete() -> None` | Delete this tag from the repository. |

### TaskGroup

An ADO task group.

| Property | Type | Description |
|---|---|---|
| `.id` | `UUID` | Task group UUID - always known, no API call. |
| `.name` | `str` | Task group name. |
| `.description` | `str \| None` | Task group description. |
| `.category` | `str \| None` | Task group category. |
| `.info` | `TaskGroupInfo` | Full task group data as returned by the API. |
| `.project` | `Project` | Project this task group belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this task group belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached task group info. |
| `.update(request: TaskGroupUpdateRequest) -> None` | Update this task group. |
| `.delete() -> None` | Delete this task group from the project. |

### Team

An Azure DevOps team within a project.

| Property | Type | Description |
|---|---|---|
| `.info` | `TeamInfo` | Full team data as returned by the API. |
| `.id` | `str` | Team UUID string. |
| `.name` | `str` | Team name. |
| `.api_call` | `ApiCall` | Team-level API call for use with raw teamsettings functions. |
| `.project` | `Project` | Project this team belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this team belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Discard cached team info. |
| `.iter_sprint_iterations(*, timeframe_filter: SprintIterationTimeframe \| None = None) -> Iterator[SprintIterationInfo]` | Iterate over sprint iterations for this team. |
| `.list_field_values() -> list[TeamFieldValue]` | Return the area-path field configuration for this team. |
| `.get_field_settings() -> TeamFieldSettings` | Return the team's default area path and all assigned area paths. |
| `.set_field_settings(settings: TeamFieldSettings) -> TeamFieldSettings` | Replace the team's default area path and assigned area paths. |
| `.add_iteration(iteration_id: UUID) -> None` | Assign an existing iteration node to this team. |
| `.remove_iteration(iteration_id: UUID) -> None` | Remove an iteration from this team's sprint backlog. |
| `.get_settings() -> TeamSettings` | Return the team settings (bugs behaviour, working days, ...). |
| `.update_settings(patch: TeamSettingsPatch) -> TeamSettings` | Change team settings; fields left as `None` are not touched. |
| `.list_boards() -> list[BoardInfo]` | Return the boards (one per backlog level) of this team. |
| `.get_board_columns(board: str) -> list[BoardColumn]` | Return the columns of a board. |
| `.set_board_columns(board: str, columns: list[BoardColumn]) -> list[BoardColumn]` | Replace all columns of a board. |
| `.get_board_rows(board: str) -> list[BoardRow]` | Return the swimlanes of a board. |
| `.set_board_rows(board: str, rows: list[BoardRow]) -> list[BoardRow]` | Replace all swimlanes of a board. |
| `.get_card_settings(board: str) -> CardSettings` | Return the card layout of a board. |
| `.set_card_settings(board: str, settings: CardSettings) -> CardSettings` | Replace the card layout of a board. |
| `.iter_members() -> Iterator[TeamMember]` | Iterate over all members of this team. |
| `.list_sprint_iterations(*, timeframe_filter: SprintIterationTimeframe \| None = None) -> list[SprintIterationInfo]` | Return all sprint iterations for this team as a list. |
| `.list_members() -> list[TeamMember]` | Return all members of this team as a list. |
| `.iter_dashboards() -> Iterator[Dashboard]` | Iterate over all dashboards for this team. |
| `.list_dashboards() -> list[Dashboard]` | Return all dashboards for this team as a list. |
| `.get_dashboard(dashboard_id: UUID) -> Dashboard` | Return a specific dashboard by ID. |

### TestResult

One test result inside a `TestRun`.

| Property | Type | Description |
|---|---|---|
| `.info` | `TestResultInfo` | The result data. |
| `.id` | `int` | Result id, unique only within `run`. |
| `.run` | `TestRun` | The run this result belongs to - zero-cost. |
| `.outcome` | `str \| None` | Outcome text, e.g. `Passed` or `Failed`. |
| `.name` | `str \| None` | The test name shown in the Tests tab. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Re-read the result from the API. |
| `.update(update: TestResultUpdate) -> None` | Change the outcome, comment or linked bugs and re-read the result. |
| `.link_bugs(work_item_ids: list[int]) -> None` | Link work items (bugs) to the result; they show in its Work items tab. |
| `.add_attachment(file_name: str, content: bytes, *, attachment_type: TestAttachmentType = 'GeneralAttachment', comment: str \| None = None) -> int` | Attach a file to this result (Attachments sub-tab of the detail pane). |
| `.iter_attachments() -> Iterator[TestAttachmentInfo]` | Iterate over the attachments of this result. |
| `.list_attachments() -> list[TestAttachmentInfo]` | Return the result attachments as a list. |
| `.get_attachment_bytes(attachment: TestAttachmentInfo) -> bytes` | Download a result attachment. |

### TestRun

One test run of a build (a row group of the build's **Tests** tab).

| Property | Type | Description |
|---|---|---|
| `.info` | `TestRunInfo` | Run data captured at construction time (or last refresh). |
| `.id` | `int` | Numeric run id. |
| `.name` | `str` | Run name. |
| `.is_deleted` | `bool` | Whether the run was deleted (the list still shows it, state `"255"`). |
| `.build` | `Build` | The build this run belongs to - zero-cost. |
| `.project` | `Project` | The project of the build - zero-cost. |
| `.api_call` | `ApiCall` | Project-level API call for direct use with pyado.raw functions. |

| Method | Description |
|---|---|
| `.refresh() -> None` | Re-read the run, including its counters, from the API. |
| `.add_results(results: list[TestResultCreate], *, read_back: bool = True) -> list['TestResult'] \| list[TestResultRef]` | Add results to the run. |
| `.complete() -> None` | Close the run (state `Completed`). |
| `.update(update: TestRunUpdate) -> None` | Update the run (state, comment, completion date) and re-read it. |
| `.delete() -> None` | Delete the run with its results. |
| `.add_attachment(file_name: str, content: bytes, *, attachment_type: TestAttachmentType = 'GeneralAttachment', comment: str \| None = None) -> int` | Attach a file to the whole run. |
| `.iter_results() -> Iterator['TestResult']` | Iterate over the results of this run. |
| `.list_results() -> list['TestResult']` | Return all results of this run as a list. |
| `.iter_attachments() -> Iterator[TestAttachmentInfo]` | Iterate over the attachments of the run itself (not of its results). |
| `.list_attachments() -> list[TestAttachmentInfo]` | Return the run attachments as a list. |
| `.get_attachment_bytes(attachment: TestAttachmentInfo) -> bytes` | Download a run attachment. |

### TimelineSession

Write progress into one build's timeline from outside the pipeline.

| Property | Type | Description |
|---|---|---|
| `.attempt` | `int` | The default attempt that this session mixes into record ids. |

| Method | Description |
|---|---|
| `.from_tokens(*, org_name: str, project_id: UUID, build_id: int, admin_token: str, system_token: str \| None = None, admin_bearer: bool = False) -> TimelineSession` | Create a session from an admin token and an optional System token. |
| `.iter_previous_attempt_records(record: BuildRecordInfo, *, attempt: int \| None = None) -> Iterator[BuildRecordInfo]` | Read the records of an earlier attempt of a retried record. |
| `.iter_records() -> Iterator[BuildRecordInfo]` | Iterate over the whole timeline of the build (one request). |
| `.list_records() -> list[BuildRecordInfo]` | Read the whole timeline (one request). |
| `.close() -> None` | Close the HTTP sessions of both credentials. |
| `.plan_id() -> UUID` | Return the plan (= timeline) id of the build. |
| `.resolve_task(display_name: str) -> TimelineTarget` | Find the step's own timeline record by its display name. |
| `.find(name: str, *, under: TimelineTarget \| None = None) -> TimelineTarget` | Find a record by name, optionally below a parent (stateless re-attach). |
| `.native_phase(step: TimelineTarget) -> TimelineTarget` | Return the native Phase that contains *step*'s job. |
| `.for_attempt(attempt: int) -> TimelineSession` | Return a session whose record ids carry a job attempt. |
| `.for_current_attempt(step: TimelineTarget) -> TimelineSession` | Return a session bound to the attempt of a native record's job. |
| `.record_id(key: str, *, attempt: int \| None = None) -> UUID` | Derive a stable record id from a key. |
| `.batch() -> Generator[None]` | Send all writes made inside the block as one request. |
| `.refresh_native() -> None` | Discard the cached native-record snapshot. |
| `.create_job(name: str, *, under: TimelineTarget, key: str \| None = None, attempt: int \| None = None, state: BuildRecordState = 'inProgress', icon: StatusIcon \| str \| None = None, order: int \| None = None, user_data: str \| None = None) -> TimelineTarget` | Create a virtual job. |
| `.create_task(name: str, *, under: TimelineTarget, key: str \| None = None, attempt: int \| None = None, state: BuildRecordState = 'inProgress', icon: StatusIcon \| str \| None = None, order: int \| None = None, user_data: str \| None = None) -> TimelineTarget` | Create a virtual task below a Job or another Task. |
| `.set_state(target: TimelineTarget, *, state: BuildRecordState \| None = None, result: BuildRecordResult \| None = None, percent: int \| None = None, user_data: str \| None = None) -> None` | Update a record's state, result, progress or user data. |
| `.finish(target: TimelineTarget, result: BuildRecordResult = 'succeeded') -> None` | Mark a record completed with *result*. |
| `.report_issues(target: TimelineTarget, issues: list[BuildIssue]) -> None` | Set a record's issues, which feed the Errors and Warnings tabs. |
| `.feed(step: TimelineTarget, lines: str) -> None` | Send lines to the live console of the step's job. |
| `.add_summaries(target: TimelineTarget, summaries: Mapping[str, str \| bytes]) -> None` | Attach summaries (markdown cards) to a Task or Job record. |
| `.iter_summaries() -> Iterator[BuildAttachmentInfo]` | Iterate over every summary of the build, whoever wrote it. |
| `.attach_log(target: TimelineTarget) -> int` | Allocate a log and attach it to a record that has none. |
| `.append_log(target: TimelineTarget, text: str, *, create: bool = False, wait: float = 60.0) -> None` | Append text to a record's persistent log. |
| `.seconds_until_system_token_expires() -> float \| None` | Return seconds until the System token stops working, if known. |
| `.complete(step: TimelineTarget, *, succeeded: bool = True, result: JobEventResult \| None = None) -> None` | Complete the agentless step so the pipeline continues. |

### VariableGroup

An Azure DevOps variable group resource.

| Property | Type | Description |
|---|---|---|
| `.info` | `VariableGroupInfo` | Variable group data captured at construction time. |
| `.id` | `int` | Numeric variable group ID. |
| `.name` | `str` | Variable group name. |
| `.variables` | `dict[str, VariableInfo]` | Current variable mapping (name → VariableInfo). |
| `.api_call` | `ApiCall` | Variable-group-level API call for direct use with pyado.raw functions. |
| `.project` | `Project` | Project this variable group belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this variable group belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.update(variables: dict[str, VariableInfo], *, name: str \| None = None, description: str \| None = None, var_group_type: str \| None = None, provider_data: Any = None) -> None` | Replace the variable group's variables (and optionally its metadata). |
| `.set_variable(var_name: str, value: str, *, is_secret: bool = False) -> None` | Set or update a single variable in the group. |
| `.unset_variable(var_name: str) -> None` | Remove a variable from the group. |
| `.refresh() -> None` | Discard cached variable group info. |
| `.delete() -> None` | Delete this variable group from the project. |

### Wiki

An ADO project wiki.

| Property | Type | Description |
|---|---|---|
| `.id` | `UUID` | Wiki UUID. |
| `.name` | `str` | Wiki name. |
| `.type` | `WikiType \| None` | Wiki type (`projectWiki` or `codeWiki`). |
| `.info` | `WikiInfo` | Full wiki data as returned by the API. |
| `.project` | `Project` | Project this wiki belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this wiki belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.iter_pages(*, recursion_level: int = 2) -> Iterator[WikiPage]` | Iterate over root pages for this wiki. |
| `.list_pages(*, recursion_level: int = 2) -> list[WikiPage]` | Return the root page tree for this wiki. |
| `.get_page(path: str, *, include_content: bool = True) -> WikiPageDetail` | Fetch a single wiki page by path. |
| `.put_page(path: str, content: str, *, version: int \| None = None) -> WikiPageDetail` | Create or update a wiki page. |
| `.delete_page(path: str, *, version: int) -> WikiPageDetail` | Delete a wiki page by path. |
| `.list_page_attachments(page_id: int) -> list[WikiPageAttachment]` | Return all attachments for a wiki page. |

### WorkItem

An Azure DevOps work item resource.

| Property | Type | Description |
|---|---|---|
| `.info` | `WorkItemInfo` | Work item data captured at construction time (or last refresh). |
| `.id` | `int` | Numeric work item ID (known from construction, no request). |
| `.title` | `str \| None` | Value of the `System.Title` field, or `None` if absent. |
| `.state` | `str \| None` | Value of the `System.State` field, or `None` if absent. |
| `.type` | `str \| None` | Value of the `System.WorkItemType` field, or `None` if absent. |
| `.assigned_to` | `Any` | Value of the `System.AssignedTo` field (identity dict), or `None`. |
| `.area_path` | `str \| None` | Value of the `System.AreaPath` field, or `None` if absent. |
| `.iteration_path` | `str \| None` | Value of the `System.IterationPath` field, or `None` if absent. |
| `.api_call` | `ApiCall` | Work-item-level API call for direct use with pyado.raw functions. |
| `.web_url` | `str` | Browser URL of this work item. |
| `.project` | `Project` | Project this work item belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this work item belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.get_field(field: str) -> Any` | Return the current value of a work item field. |
| `.refresh(expand: WorkItemExpand \| None = None) -> None` | Discard cached work item info. |
| `.update(fields: dict[str, Any], *, multiline_fields_format: dict[str, TextFormat] \| None = None) -> None` | Update work item fields. |
| `.iter_tags() -> Iterator[str]` | Iterate over the tags currently set on the work item. |
| `.add_tag(tag: str) -> None` | Add a tag to the work item. |
| `.remove_tag(tag: str) -> None` | Remove a tag from the work item. |
| `.sync_tags(desired: set[str]) -> None` | Synchronise work item tags to match *desired* exactly. |
| `.iter_comments() -> Iterator[WorkItemComment]` | Iterate over comments on the work item. |
| `.add_comment(text: str, *, comment_format: TextFormat = 'html') -> WorkItemComment` | Add a comment to the work item. |
| `.add_attachment(filename: str, content: bytes) -> WorkItemAttachmentRef` | Upload a file and attach it to the work item. |
| `.download_attachment(ref: WorkItemAttachmentRef) -> bytes` | Download the raw bytes of an uploaded attachment. |
| `.add_link(other: WorkItem, link_type: WorkItemRelationType, *, comment: str \| None = None) -> None` | Link this work item to another with the specified relation type. |
| `.create_child(work_item_type: str, title: str, extra_fields: dict[str, Any] \| None = None, *, multiline_fields_format: dict[str, TextFormat] \| None = None) -> WorkItem` | Create a new work item and link it as a child of this one. |
| `.link_pull_request(pr: PullRequest, *, comment: str \| None = None) -> None` | Link this work item to a pull request via an ArtifactLink relation. |
| `.link_build(build: Build, *, comment: str \| None = None) -> None` | Link this work item to a build via an ArtifactLink relation. |
| `.link_commit(repo: Repository, commit_id: str, *, comment: str \| None = None) -> None` | Link this work item to a git commit via an ArtifactLink relation. |
| `.iter_relations(rel_type: WorkItemRelationType \| None = None) -> Iterator[WorkItemRelation]` | Iterate over all relations on this work item. |
| `.iter_artifact_links() -> Iterator[WorkItemRelation]` | Iterate over artifact link relations (PRs, builds, commits). |
| `.iter_attachments() -> Iterator[WorkItemAttachmentRef]` | Iterate over attached-file relations as attachment references. |
| `.iter_revisions() -> Iterator[WorkItemInfo]` | Iterate over all historical revisions of this work item, oldest first. |
| `.iter_linked_work_items(rel_type: WorkItemRelationType \| None = None) -> Iterator[WorkItem]` | Iterate over work items linked to this one. |
| `.get_parent() -> WorkItem \| None` | Return the parent work item, or `None` if none exists. |
| `.iter_children() -> Iterator[WorkItem]` | Iterate over direct child work items. |
| `.list_child_ids() -> list[WorkItemId]` | Return the IDs of direct child work items without making API calls. |
| `.get_parent_id() -> int \| None` | Return the ID of the parent work item without making API calls. |
| `.remove_link(relation: WorkItemRelation) -> None` | Remove a specific relation from this work item. |
| `.remove_work_item_links(other: WorkItem) -> None` | Remove all relations between this work item and *other*. |
| `.move(*, iteration_path: str \| None = None, area_path: str \| None = None) -> None` | Move this work item to a different iteration and/or area path. |
| `.delete(*, destroy: bool = False) -> None` | Delete this work item. |
| `.restore() -> None` | Restore this work item from the Recycle Bin. |
| `.update_comment(comment_id: int, text: str) -> WorkItemComment` | Update the text of an existing comment. |
| `.remove_comment(comment_id: int) -> None` | Delete a comment from this work item. |
| `.list_tags() -> list[str]` | Return all tags on this work item as a list. |
| `.list_comments() -> list[WorkItemComment]` | Return all comments on this work item as a list. |
| `.list_relations(rel_type: WorkItemRelationType \| None = None) -> list[WorkItemRelation]` | Return all relations on this work item as a list. |
| `.list_artifact_links() -> list[WorkItemRelation]` | Return all artifact link relations as a list. |
| `.list_attachments() -> list[WorkItemAttachmentRef]` | Return all attached-file relations as a list. |
| `.list_revisions() -> list[WorkItemInfo]` | Return all historical revisions of this work item as a list. |
| `.list_linked_work_items(rel_type: WorkItemRelationType \| None = None) -> list[WorkItem]` | Return all linked work items as a list. |
| `.list_children() -> list[WorkItem]` | Return all child work items as a list. |

### WorkItemType

Metadata about an ADO work item type.

| Property | Type | Description |
|---|---|---|
| `.name` | `str` | Work item type display name (e.g. `"Bug"`). |
| `.description` | `str` | Work item type description. |
| `.color` | `str \| None` | Hex color code for this work item type. |
| `.icon` | `WorkItemTypeIcon \| None` | Icon descriptor for this work item type. |
| `.reference_name` | `str` | Fully-qualified reference name. |
| `.info` | `WorkItemTypeInfo` | Full work item type data as returned by the API. |
| `.project` | `Project` | Project this work item type belongs to - zero-cost. |
| `.org` | `Organization` | Organisation this work item type belongs to - zero-cost. |

| Method | Description |
|---|---|
| `.iter_states() -> Iterator[WorkItemStateInfo]` | Iterate over state definitions for this work item type. |
| `.list_states() -> list[WorkItemStateInfo]` | Return all state definitions for this work item type as a list. |
| `.iter_fields() -> Iterator[WorkItemFieldInfo]` | Iterate over field definitions for this work item type. |
| `.list_fields() -> list[WorkItemFieldInfo]` | Return all field definitions for this work item type as a list. |

### int

int([x]) -> integer

---

## Scoped API call helpers

These return a new `ApiCall` that points at one resource.  Build them once and reuse them: the underlying `requests.Session` is cached on the token.

| Function | Description |
|---|---|
| `get_agent_pool_api_call(org_api_call: ApiCall, pool_id: int) -> ApiCall` | Build an agent-pool-scoped API call. |
| `get_build_api_call(project_api_call: ApiCall, build_id: int) -> ApiCall` | Get the API call for a specific build run. |
| `get_container_api_call(organization_api_call: ApiCall, container_id: int) -> ApiCall` | Get the call for one build file container. |
| `get_dashboard_api_call(team_api_call: ApiCall, dashboard_id: UUID) -> ApiCall` | Build a dashboard-scoped API call. |
| `get_environment_api_call(project_api_call: ApiCall, environment_id: int) -> ApiCall` | Build an environment-scoped API call. |
| `get_job_api_call(project_api_call: ApiCall, hub_name: str, plan_id: UUID, timeline_id: UUID, job_id: UUID) -> ApiCall` | Get job API call. |
| `get_log_api_call(project_api_call: ApiCall, hub_name: str, plan_id: UUID, log_id: int) -> ApiCall` | Get job log API call. |
| `get_plan_api_call(project_api_call: ApiCall, hub_name: str, plan_id: UUID) -> ApiCall` | Get plan API call. |
| `get_policy_configuration_api_call(project_api_call: ApiCall, config_id: int) -> ApiCall` | Build a policy-configuration-scoped API call. |
| `get_profile_api_call(session: Session) -> ApiCall` | Construct the API call for the user profile endpoint. |
| `get_pull_request_api_call(project_api_call: ApiCall, repository_id: UUID, pr_id: int) -> ApiCall` | Get pull request API call. |
| `get_repository_api_call(project_api_call: ApiCall, repository_id: UUID) -> ApiCall` | Get repository API call. |
| `get_search_api_call(session: Session, org_name: str) -> ApiCall` | Build the org-scoped search API call (almsearch.dev.azure.com). |
| `get_secure_file_api_call(project_api_call: ApiCall, file_id: UUID) -> ApiCall` | Build a secure-file-scoped API call. |
| `get_test_results_api_call(project_api_call: ApiCall) -> ApiCall` | Return the call for the test-results service of a project. |
| `get_timeline_api_call(project_api_call: ApiCall, hub_name: str, plan_id: UUID, timeline_id: UUID) -> ApiCall` | Get timeline API call. |
| `get_variable_group_api_call(project_api_call: ApiCall, var_group_id: int) -> ApiCall` | Get the API call for a specific variable group. |
| `get_vssps_api_call(session: Session, org_name: str) -> ApiCall` | Construct an API call targeting the vssps service for an organisation. |
| `get_work_item_api_call(project_api_call: ApiCall, work_item_id: int) -> ApiCall` | Get the API call for a specific work item. |

---

## Raw functions

413 functions in `pyado.raw`, grouped by the module that defines them (`raw/<area>/<module>.py`).  The first argument is an `ApiCall` (project, organisation, build, ... level, see *Scoped API call helpers*).  `iter_*` yields lazily, `list_*` returns a list, `make_*` builds a value without a request.  Request bodies are Pydantic models; responses are Pydantic models.

### `_core/_core`

| Function | Description |
|---|---|
| `get_session(pat: str \| None = None, bearer_token: str \| None = None, azure_credentials: TokenCredential \| None = None, *, trust_env: bool = False) -> Session` | Return a new session configured via `_setup_session`. |
| `mount_retries(session: Session, policy: RetryPolicy) -> Session` | Make *session* retry throttled requests according to *policy*. |

### `boards/board`

| Function | Description |
|---|---|
| `get_board_columns(team_api: ApiCall, board_id: str) -> list[BoardColumn]` | Return the column definitions for a board. |
| `get_board_rows(team_api: ApiCall, board_id: str) -> list[BoardRow]` | Return the swimlane (row) definitions for a board. |
| `get_boards(team_api: ApiCall) -> list[BoardInfo]` | Return all boards visible to the team. |
| `get_card_settings(team_api: ApiCall, board_id: str) -> CardSettings` | Return the card settings for a board. |
| `put_board_columns(team_api: ApiCall, board_id: str, columns: list[BoardColumn]) -> list[BoardColumn]` | Replace all column definitions on a board. |
| `put_board_rows(team_api: ApiCall, board_id: str, rows: list[BoardRow]) -> list[BoardRow]` | Replace all swimlane (row) definitions on a board. |
| `put_card_settings(team_api: ApiCall, board_id: str, settings: CardSettings) -> CardSettings` | Replace card settings on a board. |

### `boards/team`

| Function | Description |
|---|---|
| `get_team(org_api_call: ApiCall, project_name: str, team_name_or_id: str) -> TeamInfo` | Return a specific team by name or ID. |
| `iter_team_members(org_api_call: ApiCall, project_name: str, team_id: str) -> Iterator[TeamMember]` | Iterate over all members of a team. |
| `iter_teams(org_api_call: ApiCall, project_name: str) -> Iterator[TeamInfo]` | Iterate over all teams in a project. |
| `list_team_members(org_api_call: ApiCall, project_name: str, team_id: str) -> list[TeamMember]` | Return all members of a team as a list. |
| `list_teams(org_api_call: ApiCall, project_name: str) -> list[TeamInfo]` | Return all teams for the project as a list. |

### `boards/team_settings`

| Function | Description |
|---|---|
| `get_team_iterations(team_api: ApiCall) -> list[SprintIterationInfo]` | Return the list of iterations the team subscribes to. |
| `get_team_settings(team_api: ApiCall) -> TeamSettings` | Return the team settings for the given team. |
| `patch_team_field_values(team_api: ApiCall, settings: TeamFieldSettings) -> TeamFieldSettings` | Update team field values (area-path assignments) via PATCH. |
| `patch_team_settings(team_api: ApiCall, patch: TeamSettingsPatch) -> TeamSettings` | Update team settings via PATCH. |

### `boards/test_plan`

| Function | Description |
|---|---|
| `delete_test_case(project_api_call: ApiCall, work_item_id: int) -> None` | Delete a Test Case work item permanently. |
| `delete_test_plan(project_api_call: ApiCall, plan_id: int) -> None` | Delete a test plan together with its suites. |
| `delete_test_suite(project_api_call: ApiCall, plan_id: int, suite_id: int) -> None` | Delete a test suite (its child suites go with it). |
| `get_test_plan(project_api_call: ApiCall, plan_id: int) -> TestPlanInfo` | Return a single test plan. |
| `iter_test_cases(project_api_call: ApiCall, plan_id: int, suite_id: int) -> Iterator[TestCaseInfo]` | Iterate over the test cases of a test suite. |
| `iter_test_plans(project_api_call: ApiCall, *, owner: str \| None = None, active_only: bool = False) -> Iterator[TestPlanInfo]` | Iterate over the test plans of a project. |
| `iter_test_suites(project_api_call: ApiCall, plan_id: int, *, as_tree: bool = False) -> Iterator[TestSuiteInfo]` | Iterate over the test suites of a test plan. |
| `list_test_cases(project_api_call: ApiCall, plan_id: int, suite_id: int) -> list[TestCaseInfo]` | Return all test cases of a test suite as a list. |
| `list_test_plans(project_api_call: ApiCall, *, owner: str \| None = None, active_only: bool = False) -> list[TestPlanInfo]` | Return all test plans of a project as a list. |
| `list_test_suites(project_api_call: ApiCall, plan_id: int, *, as_tree: bool = False) -> list[TestSuiteInfo]` | Return all test suites of a test plan as a list. |
| `post_test_cases(project_api_call: ApiCall, plan_id: int, suite_id: int, requests: list[TestCaseAddRequest]) -> list[TestCaseInfo]` | Add existing Test Case work items to a static suite. |
| `post_test_plan(project_api_call: ApiCall, request: TestPlanCreateRequest) -> TestPlanInfo` | Create a test plan (needs a Basic + Test Plans access level). |
| `post_test_suite(project_api_call: ApiCall, plan_id: int, request: TestSuiteCreateRequest) -> TestSuiteInfo` | Create a test suite in a plan. |

### `boards/work_item`

| Function | Description |
|---|---|
| `delete_classification_node(project_api_call: ApiCall, path: str \| None, *, node_type: ClassificationNodeUrlType, reclassify_id: int \| None = None) -> None` | Delete a classification node (iteration or area). |
| `delete_team_iteration(team_api_call: ApiCall, iteration_id: UUID) -> None` | Remove an iteration from a team's sprint backlog. |
| `delete_work_item(work_item_api_call: ApiCall, *, destroy: bool = False) -> None` | Delete a work item (soft by default, permanently with `destroy`). |
| `delete_work_item_attachment(project_api_call: ApiCall, attachment_id: str) -> DestroyedAttachment` | Permanently delete an attachment (the blob, not just a work item link). |
| `delete_work_item_comment(work_item_api_call: ApiCall, comment_id: int) -> None` | Delete a comment from a work item. |
| `get_classification_node(project_api_call: ApiCall, path: str \| None = None, *, node_type: ClassificationNodeUrlType, depth: int = 1) -> ClassificationNode` | Return the classification node tree for a project. |
| `get_query_folder(project_api_call: ApiCall, folder_id: str, *, depth: int = 1, expand: WorkItemQueryExpand = 'all') -> WorkItemQuery` | Return the children of a specific WIT query folder by GUID. |
| `get_query_tree(project_api_call: ApiCall, *, depth: int = 2, expand: WorkItemQueryExpand = 'all') -> list[WorkItemQuery]` | Return the root-level WIT saved-query folders for a project. |
| `get_team_field_settings(team_api_call: ApiCall) -> TeamFieldSettings` | Return the full team area-path configuration, including the default path. |
| `get_team_field_values(team_api_call: ApiCall) -> list[TeamFieldValue]` | Return the team area-path field values configuration. |
| `get_wiql_by_id(project_api_call: ApiCall, query_id: str) -> list[WorkItemRef]` | Execute a saved query by ID and return its work item references. |
| `get_work_item(work_item_api_call: ApiCall, *, expand: WorkItemExpand \| None = None) -> WorkItemInfo` | Fetch a single work item by ID. |
| `get_work_item_api_call(project_api_call: ApiCall, work_item_id: int) -> ApiCall` | Get the API call for a specific work item. |
| `get_work_item_attachment_bytes(project_api_call: ApiCall, attachment_id: str) -> bytes` | Download the raw bytes of an uploaded work item attachment. |
| `iter_sprint_iterations(team_api_call: ApiCall, timeframe_filter: SprintIterationTimeframe \| None = None) -> Iterator[SprintIterationInfo]` | Iterate over the sprint iterations for a team. |
| `iter_work_item_comments(work_item_api_call: ApiCall) -> Iterator[WorkItemComment]` | Iterate over comments on a work item. |
| `iter_work_item_revisions(work_item_api_call: ApiCall) -> Iterator[WorkItemInfo]` | Iterate over all historical revisions of a work item, oldest first. |
| `iter_work_item_type_categories(project_api_call: ApiCall) -> Iterator[WorkItemTypeCategoryInfo]` | Iterate over all work item type categories in a project. |
| `iter_work_item_type_fields(project_api_call: ApiCall, work_item_type: str) -> Iterator[WorkItemFieldInfo]` | Iterate over field definitions for a specific work item type. |
| `iter_work_item_type_states(project_api_call: ApiCall, work_item_type: str) -> Iterator[WorkItemStateInfo]` | Iterate over state definitions for a specific work item type. |
| `iter_work_item_types(project_api_call: ApiCall) -> Iterator[WorkItemTypeInfo]` | Iterate over all work item types in a project. |
| `list_sprint_iterations(team_api_call: ApiCall, timeframe_filter: SprintIterationTimeframe \| None = None) -> list[SprintIterationInfo]` | Return all sprint iterations for a team as a list. |
| `list_work_item_comments(work_item_api_call: ApiCall) -> list[WorkItemComment]` | Return all comments on a work item as a list. |
| `list_work_item_revisions(work_item_api_call: ApiCall) -> list[WorkItemInfo]` | Return all revisions of a work item as a list. |
| `list_work_item_type_categories(project_api_call: ApiCall) -> list[WorkItemTypeCategoryInfo]` | Return all work item type categories in a project as a list. |
| `list_work_item_type_fields(project_api_call: ApiCall, work_item_type: str) -> list[WorkItemFieldInfo]` | Return the field definitions for a specific work item type as a list. |
| `list_work_item_type_states(project_api_call: ApiCall, work_item_type: str) -> list[WorkItemStateInfo]` | Return the state definitions for a specific work item type as a list. |
| `list_work_item_types(project_api_call: ApiCall) -> list[WorkItemTypeInfo]` | Return all work item types in a project as a list. |
| `patch_classification_node(project_api_call: ApiCall, path: str \| None, request: ClassificationNodePatchRequest, *, node_type: ClassificationNodeUrlType) -> ClassificationNode` | Update a classification node (rename and/or change dates). |
| `patch_recycle_bin_work_item(project_api_call: ApiCall, work_item_id: int) -> None` | Restore a soft-deleted work item from the Recycle Bin. |
| `patch_work_item(work_item_api_call: ApiCall, json_patches: list[JsonPatchAdd \| JsonPatchRemove]) -> WorkItemInfo` | Update a work item via JSON Patch operations. |
| `patch_work_item_comment(work_item_api_call: ApiCall, comment_id: int, text: str) -> WorkItemComment` | Update the text of an existing work item comment. |
| `post_classification_node(project_api_call: ApiCall, request: ClassificationNodeRequest, parent_path: str \| None = None, *, node_type: ClassificationNodeUrlType) -> ClassificationNode` | Create a classification node under a parent path. |
| `post_send_mail(project_api_call: ApiCall, request: WorkItemMailRequest) -> None` | Send a work item mail through the ADO work item mail service. |
| `post_team_iteration(team_api_call: ApiCall, iteration_id: UUID) -> SprintIterationInfo` | Assign an existing iteration to a team. |
| `post_wiql(project_api_call: ApiCall, query: str) -> list[WorkItemRef]` | Execute a WIQL query and return work item references. |
| `post_work_item(project_api_call: ApiCall, ticket_type: str, json_patches: list[JsonPatchAdd \| JsonPatchRemove]) -> WorkItemInfo` | Create a new work item of the given type. |
| `post_work_item_attachment_upload(project_api_call: ApiCall, filename: str, content: bytes) -> WorkItemAttachmentRef` | Upload a file as a work item attachment. |
| `post_work_item_comment(work_item_api_call: ApiCall, text: str, *, comment_format: TextFormat = 'html') -> WorkItemComment` | Add a comment to a work item. |
| `post_work_items_batch(project_api_call: ApiCall, request: WorkItemBatchRequest) -> list[WorkItemInfo]` | Fetch a batch of work items. |

### `core/audit`

| Function | Description |
|---|---|
| `iter_audit_log(org_api_call: ApiCall, *, start_time: datetime \| None = None, end_time: datetime \| None = None, batch_size: int \| None = None, skip_aggregation: bool = False) -> Iterator[AuditLogEntry]` | Iterate over audit log entries, following the continuation token. |
| `iter_audit_streams(org_api_call: ApiCall) -> Iterator[AuditStreamInfo]` | Iterate over the audit streams of an organisation. |
| `list_audit_log(org_api_call: ApiCall, *, start_time: datetime \| None = None, end_time: datetime \| None = None, batch_size: int \| None = None, skip_aggregation: bool = False) -> list[AuditLogEntry]` | Return all audit log entries of the window as a list. |
| `list_audit_streams(org_api_call: ApiCall) -> list[AuditStreamInfo]` | Return all audit streams of an organisation as a list. |
| `post_audit_stream(org_api_call: ApiCall, request: AuditStreamCreateRequest, *, days_to_backfill: int = 0) -> AuditStreamInfo` | Create an audit stream. |

### `core/download`

| Function | Description |
|---|---|
| `get_ado_url_bytes(session: Session, url: str) -> bytes` | Download an absolute Azure DevOps URL using the authenticated session. |
| `get_ado_url_content(session: Session, url: str) -> DownloadedContent` | Download an Azure DevOps URL and report its media type. |

### `core/identity`

| Function | Description |
|---|---|
| `delete_graph_membership(vssps_call: ApiCall, subject_descriptor: str, container_descriptor: str) -> None` | Remove a user (or group) from a group. |
| `get_graph_user(vssps_call: ApiCall, descriptor: str) -> GraphUser` | Return a single graph user by subject descriptor. |
| `get_identities(vssps_call: ApiCall, descriptors: list[str], *, strict: bool = False) -> dict[str, IdentityInfo]` | Look up identities by subject descriptor. |
| `get_identities_by_ids(vssps_call: ApiCall, identity_ids: list[str], *, query_membership: IdentityMembership = 'None') -> dict[str, IdentityInfo]` | Look up identities by identity id, optionally with their memberships. |
| `get_vssps_api_call(session: Session, org_name: str) -> ApiCall` | Construct an API call targeting the vssps service for an organisation. |
| `iter_graph_groups(vssps_call: ApiCall) -> Iterator[GraphGroup]` | Iterate over all graph groups in the organisation. |
| `iter_graph_memberships(vssps_call: ApiCall, descriptor: str) -> Iterator[str]` | Iterate over the member descriptors of a group (direction=Down). |
| `iter_graph_users(vssps_call: ApiCall) -> Iterator[GraphUser]` | Iterate over all graph users in the organisation. |
| `iter_personal_access_tokens(vssps_call: ApiCall, subject_descriptor: str, *, page_size: int = 100) -> Iterator[PersonalAccessToken]` | Iterate over all personal access tokens of one user (token admin API). |
| `iter_user_entitlements(vssps_call: ApiCall) -> Iterator[UserEntitlement]` | Iterate over all user entitlements in the organisation. |
| `list_graph_groups(vssps_call: ApiCall) -> list[GraphGroup]` | Return all graph groups as a list. |
| `list_graph_memberships(vssps_call: ApiCall, descriptor: str) -> list[str]` | Return the member descriptors of a group (direction=Down). |
| `list_graph_users(vssps_call: ApiCall) -> list[GraphUser]` | Return all graph users as a list. |
| `list_personal_access_tokens(vssps_call: ApiCall, subject_descriptor: str, *, page_size: int = 100) -> list[PersonalAccessToken]` | Return all personal access tokens of one user (token admin API). |
| `list_user_entitlements(vssps_call: ApiCall) -> list[UserEntitlement]` | Return all user entitlements as a list. |
| `patch_user_entitlement(vssps_call: ApiCall, user_id: UUID, access_level: AccessLevel) -> UserEntitlement` | Update the access level for an existing user entitlement. |
| `post_user_entitlement(vssps_call: ApiCall, request: UserEntitlementCreateRequest) -> UserEntitlement` | Add a user to the organisation with an access level. |
| `put_graph_membership(vssps_call: ApiCall, subject_descriptor: str, container_descriptor: str) -> GraphMembership` | Add a user (or group) to a group. |
| `query_graph_groups(vssps_call: ApiCall, query: str) -> list[GraphGroup]` | Search groups by name (read-only POST). |
| `query_graph_users(vssps_call: ApiCall, query: str) -> list[GraphUser]` | Search users by name, mail or principal name (read-only POST). |

### `core/process`

| Function | Description |
|---|---|
| `delete_behavior(org_api_call: ApiCall, process_id: UUID, behavior_ref: str) -> None` | Delete a behavior from a process. |
| `delete_process(org_api_call: ApiCall, process_id: UUID) -> None` | Delete a process template from the organisation. |
| `delete_work_item_type(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str) -> None` | Delete a work item type from a process. |
| `delete_work_item_type_field(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str, field_ref: str) -> None` | Remove a field from a work item type in a process. |
| `delete_work_item_type_rule(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str, rule_id: str) -> None` | Delete a rule from a work item type in a process. |
| `delete_work_item_type_state(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str, state_id: str) -> None` | Delete a state from a work item type in a process. |
| `get_process(org_api_call: ApiCall, process_id: UUID) -> ProcessDetail` | Fetch a single process template by ID without sub-resources. |
| `get_process_info(org_api_call: ApiCall, project_api_call: ApiCall, template_type_id: UUID) -> ProcessDetail` | Gather composite process information for a project. |
| `iter_processes(org_api_call: ApiCall) -> Iterator[ProcessDetail]` | Iterate over all work process templates in the organisation. |
| `list_processes(org_api_call: ApiCall) -> list[ProcessDetail]` | Return all work process templates in the organisation as a list. |
| `patch_behavior(org_api_call: ApiCall, process_id: UUID, behavior_ref: str, request: ProcessBehaviorUpdateRequest) -> ProcessBehaviorInfo` | Update a behavior in a process. |
| `patch_process(org_api_call: ApiCall, process_id: UUID, request: ProcessUpdateRequest) -> ProcessDetail` | Update an existing process template. |
| `patch_work_item_type(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str, request: ProcessWorkItemTypeUpdateRequest) -> ProcessWITInfo` | Update a work item type in a process. |
| `patch_work_item_type_field(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str, field_ref: str, request: ProcessWorkItemTypeFieldUpdateRequest) -> ProcessWorkItemField` | Update a field on a work item type in a process. |
| `patch_work_item_type_rule(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str, rule_id: str, request: ProcessWorkItemTypeRuleUpdateRequest) -> ProcessWorkItemRule` | Update a rule on a work item type in a process. |
| `patch_work_item_type_state(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str, state_id: str, request: ProcessWorkItemTypeStateUpdateRequest) -> ProcessWorkItemState` | Update a state on a work item type in a process. |
| `post_behavior(org_api_call: ApiCall, process_id: UUID, request: ProcessBehaviorCreateRequest) -> ProcessBehaviorInfo` | Create a behavior in a process. |
| `post_process(org_api_call: ApiCall, request: ProcessCreateRequest) -> ProcessDetail` | Create a new inherited process template. |
| `post_work_item_type(org_api_call: ApiCall, process_id: UUID, request: ProcessWorkItemTypeCreateRequest) -> ProcessWITInfo` | Create a work item type in a process. |
| `post_work_item_type_field(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str, request: ProcessWorkItemTypeFieldAddRequest) -> ProcessWorkItemField` | Add a field to a work item type in a process. |
| `post_work_item_type_rule(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str, request: ProcessWorkItemTypeRuleCreateRequest) -> ProcessWorkItemRule` | Create a rule on a work item type in a process. |
| `post_work_item_type_state(org_api_call: ApiCall, process_id: UUID, work_item_type_ref: str, request: ProcessWorkItemTypeStateCreateRequest) -> ProcessWorkItemState` | Create a state on a work item type in a process. |

### `core/profile`

| Function | Description |
|---|---|
| `get_connection_data(org_api_call: ApiCall) -> ConnectionData` | Return connection data for the organisation including the authenticated user. |
| `get_my_profile(profile_api_call: ApiCall) -> UserProfile` | Return the profile of the currently authenticated user. |
| `get_profile_api_call(session: Session) -> ApiCall` | Construct the API call for the user profile endpoint. |

### `core/project`

| Function | Description |
|---|---|
| `get_project(org_api_call: ApiCall, name: str, *, include_capabilities: bool = False) -> ProjectInfo` | Return details for a single project by name or UUID string. |
| `iter_projects(base_api_call: ApiCall) -> Iterator[ProjectInfo]` | Iterate over all projects in the ADO organisation. |
| `list_projects(base_api_call: ApiCall) -> list[ProjectInfo]` | Return all projects as a list. |

### `core/search`

| Function | Description |
|---|---|
| `get_search_api_call(session: Session, org_name: str) -> ApiCall` | Build the org-scoped search API call (almsearch.dev.azure.com). |
| `post_code_search(search_api_call: ApiCall, request: CodeSearchRequest) -> Iterator[CodeSearchResult]` | Search for code across the organisation or project. |
| `post_package_search(search_api_call: ApiCall, request: SearchRequest) -> Iterator[PackageSearchResult]` | Search for packages across the organisation or project. |
| `post_wiki_search(search_api_call: ApiCall, request: SearchRequest) -> Iterator[WikiSearchResult]` | Search for wiki pages across the organisation or project. |
| `post_work_item_search(search_api_call: ApiCall, request: SearchRequest) -> Iterator[WorkItemSearchResult]` | Search for work items across the organisation or project. |

### `core/security`

| Function | Description |
|---|---|
| `delete_namespace_acl(org_api: ApiCall, namespace_id: str, token: str) -> None` | Delete the entire ACL entry at a security namespace token. |
| `get_identities_by_descriptor(org_api: ApiCall, storage_keys: list[str]) -> dict[str, str]` | Resolve storage-key descriptors to subject-descriptor format. |
| `get_identities_by_subject_descriptor(org_api: ApiCall, subject_descriptors: list[str]) -> dict[str, str]` | Resolve subject descriptors to storage-key format. |
| `get_namespace_acl(org_api: ApiCall, namespace_id: str, token: str) -> list[AceEntry]` | Return all ACEs for a security namespace token. |
| `get_namespace_acl_info(org_api: ApiCall, namespace_id: str, token: str, *, include_extended_info: bool = False) -> NamespaceAcl \| None` | Return the ACL stored at a security token, including inheritance. |
| `get_namespace_actions(org_api: ApiCall, namespace_id: str) -> dict[str, int]` | Return a name-to-bit mapping for an ADO security namespace. |
| `get_namespace_names(org_api: ApiCall) -> dict[str, str]` | Return a case-insensitive name-to-GUID map for all security namespaces. |
| `iter_security_namespaces(org_api: ApiCall) -> Iterator[SecurityNamespaceInfo]` | Iterate over all security namespaces of the organisation. |
| `make_build_token(project_id: str \| UUID, definition_id: str \| int \| None = None) -> str` | Build a "Build" namespace security token. |
| `make_classification_node_token(node_ids: str \| UUID) -> str` | Build a "CSS" (area) or "Iteration" namespace security token. |
| `make_environment_token(project_id: str \| UUID, environment_id: str \| int \| None = None) -> str` | Build an "Environment" namespace security token. |
| `make_git_repo_token(project_id: str \| UUID, repo_id: str \| UUID \| None = None) -> str` | Build a "Git Repositories" namespace security token. |
| `parse_classification_node_token(token: str) -> list[str] \| None` | Split a classification-node token back into its node GUIDs. |
| `post_namespace_acl(org_api: ApiCall, namespace_id: str, token: str, aces: list[AceEntry], *, inherit_permissions: bool = True) -> None` | Replace all ACEs at a security namespace token (exclusive, merge=false). |

### `overview/dashboard`

| Function | Description |
|---|---|
| `get_dashboard(dashboard_api_call: ApiCall) -> DashboardInfo` | Return the detail for a single dashboard, including its widgets. |
| `get_dashboard_api_call(team_api_call: ApiCall, dashboard_id: UUID) -> ApiCall` | Build a dashboard-scoped API call. |
| `iter_dashboards(team_api_call: ApiCall) -> Iterator[DashboardInfo]` | Iterate over all dashboards for a team. |
| `list_dashboards(team_api_call: ApiCall) -> list[DashboardInfo]` | Return all dashboards for a team as a list. |

### `overview/wiki`

| Function | Description |
|---|---|
| `delete_wiki_page(project_api_call: ApiCall, wiki_id: UUID, path: str, *, version: int) -> WikiPageDetail` | Delete a wiki page by path. |
| `get_wiki_page(project_api_call: ApiCall, wiki_id: UUID, path: str, *, include_content: bool = True) -> WikiPageDetail` | Fetch a single wiki page by path. |
| `get_wiki_page_attachments(project_api_call: ApiCall, wiki_id: UUID, page_id: int) -> list[WikiPageAttachment]` | Return all attachments for a wiki page. |
| `get_wiki_pages(project_api_call: ApiCall, wiki_id: UUID, *, recursion_level: int = 2) -> list[WikiPage]` | Return the root page tree for a wiki. |
| `iter_wikis(project_api_call: ApiCall) -> Iterator[WikiInfo]` | Iterate over all wikis in a project. |
| `list_wikis(project_api_call: ApiCall) -> list[WikiInfo]` | Return all wikis in a project as a list. |
| `put_wiki_page(project_api_call: ApiCall, wiki_id: UUID, path: str, content: str, *, version: int \| None = None) -> WikiPageDetail` | Create or update a wiki page. |

### `pipelines/agent`

| Function | Description |
|---|---|
| `get_agent_pool(org_api_call: ApiCall, pool_id: int) -> AgentPoolInfo` | Return a single agent pool by ID. |
| `get_agent_pool_api_call(org_api_call: ApiCall, pool_id: int) -> ApiCall` | Build an agent-pool-scoped API call. |
| `get_agent_queue(project_api_call: ApiCall, queue_id: int) -> AgentQueueInfo` | Return a single agent queue by ID. |
| `has_agent_pool_permissions(org_api_call: ApiCall, pool_id: int, permissions: int) -> bool` | Check whether the calling identity holds permissions on an agent pool. |
| `iter_agent_pools(org_api_call: ApiCall) -> Iterator[AgentPoolInfo]` | Iterate over all agent pools in the organisation. |
| `iter_agent_queues(project_api_call: ApiCall) -> Iterator[AgentQueueInfo]` | Iterate over all agent queues in a project. |
| `iter_agents(pool_api_call: ApiCall) -> Iterator[AgentInfo]` | Iterate over all agents in a pool. |
| `list_agent_pools(org_api_call: ApiCall) -> list[AgentPoolInfo]` | Return all agent pools in the organisation as a list. |
| `list_agent_queues(project_api_call: ApiCall) -> list[AgentQueueInfo]` | Return all agent queues in the project as a list. |
| `list_agents(pool_api_call: ApiCall) -> list[AgentInfo]` | Return all agents in a pool as a list. |

### `pipelines/agent_protocol`

| Function | Description |
|---|---|
| `decrypt_message_body(aes_key: bytes, iv: str, body: str) -> str` | Decrypt an AES-CBC (PKCS7) message body. |
| `decrypt_session_key(key: RSAPrivateKey, wrapped: str, *, use_sha256: bool = False) -> bytes` | Unwrap the AES session key with the agent's RSA private key. |
| `delete_agent(pool_api_call: ApiCall, agent_id: int) -> None` | Remove an agent from its pool. |
| `delete_agent_message(pool_api_call: ApiCall, session_id: UUID, message_id: int) -> None` | Acknowledge (consume) a message. |
| `delete_agent_session(pool_api_call: ApiCall, session_id: UUID) -> None` | Close a message session. |
| `generate_agent_keypair() -> RSAPrivateKey` | Generate the 2048-bit RSA key an agent registers with. |
| `get_agent_message(pool_api_call: ApiCall, session_id: UUID, *, last_message_id: int \| None = None) -> AgentMessage \| None` | Long-poll the pool for the next message. |
| `make_agent_public_key(key: RSAPrivateKey) -> AgentPublicKey` | Build the public-key block the server expects. |
| `make_client_assertion(key: RSAPrivateKey, client_id: UUID, audience: str, *, now: datetime \| None = None) -> str` | Build the RS256 JWT an agent presents to get an access token. |
| `parse_job_request(body: str) -> AgentJobRequestMessage` | Parse the decrypted body of a `PipelineAgentJobRequest` message. |
| `patch_job_request(pool_api_call: ApiCall, *, request_id: int, lock_token: UUID, agent_id: int, locked_until: datetime \| None = None, finish_time: datetime \| None = None, result: JobRequestResult \| None = None) -> TaskAgentJobRequest` | Renew the lock of a job request, or finish it with a result. |
| `post_agent(pool_api_call: ApiCall, *, name: str, version: str, os_description: str, public_key: AgentPublicKey, labels: list[str] \| None = None, system_capabilities: dict[str, str] \| None = None, user_capabilities: dict[str, str] \| None = None) -> AgentRegistration` | Register a new agent in a pool. |
| `post_agent_access_token(authorization_url: str, client_id: UUID, key: RSAPrivateKey) -> AgentAccessToken` | Exchange a signed client assertion for an agent bearer token. |
| `post_agent_session(pool_api_call: ApiCall, *, agent_id: int, agent_name: str, agent_version: str \| None = None, owner_name: str \| None = None, session_id: UUID \| None = None) -> AgentSessionInfo` | Open a message session for an agent (needs the agent's own token). |
| `post_job_completed(plan_api_call: ApiCall, *, job_id: UUID, request_id: int, result: JobRequestResult) -> None` | Raise the `JobCompleted` plan event that ends a job. |
| `private_key_from_pem(pem: str) -> RSAPrivateKey` | Load an RSA private key from PEM text. |
| `private_key_to_pem(key: RSAPrivateKey) -> str` | Serialise a private key to unencrypted PKCS#8 PEM text. |

### `pipelines/attachment`

| Function | Description |
|---|---|
| `get_build_container_id(project_api_call: ApiCall, build_id: int) -> int \| None` | Find the id of a build's file container. |
| `get_container_api_call(organization_api_call: ApiCall, container_id: int) -> ApiCall` | Get the call for one build file container. |
| `get_container_item_bytes(container_api_call: ApiCall, item_path: str, *, decompress: bool = True) -> bytes` | Read one file from a build file container as bytes. |
| `get_container_item_text(container_api_call: ApiCall, item_path: str, *, decompress: bool = True) -> str` | Read one file from a build file container as text. |
| `iter_build_attachments(project_api_call: ApiCall, build_id: int, attachment_type: str) -> Iterator[BuildAttachmentInfo]` | Iterate over a build's timeline attachments of one type. |
| `iter_build_summaries(project_api_call: ApiCall, build_id: int) -> Iterator[BuildAttachmentInfo]` | Iterate over every summary of a build, whoever wrote it. |
| `iter_container_items(container_api_call: ApiCall, item_path: str = '') -> Iterator[ContainerItem]` | List the items below `item_path` in a build file container. |
| `make_container_artifact_data(container_id: int, folder: str) -> str` | Build the `resource.data` string of a container artifact. |
| `make_report_artifact_request(container_id: int, folder: str, *, size: int, browsable: bool = True) -> ArtifactLinkRequest` | Build the artifact request that makes `folder` the build's report. |
| `post_build_artifact(project_api_call: ApiCall, build_id: int, request: ArtifactLinkRequest) -> BuildArtifact` | Associate a container path with a build as an artifact. |
| `publish_coverage_report(organization_api_call: ApiCall, project_api_call: ApiCall, build_id: int, container_id: int, files: Mapping[str, bytes]) -> BuildArtifact` | Upload a coverage report folder and link it, so the Code Coverage tab shows it. |
| `put_container_file(container_api_call: ApiCall, item_path: str, content: bytes) -> ContainerItem` | Upload one file into a build file container. |
| `put_record_attachment(timeline_api_call: ApiCall, record_id: str, attachment_type: str, name: str, content: bytes) -> RecordAttachment` | Attach a file to a timeline record (task summary, custom attachment). |
| `put_record_summaries(timeline_api_call: ApiCall, record_id: str, summaries: Mapping[str, str \| bytes]) -> list[RecordAttachment]` | Attach several summaries to one timeline record. |

### `pipelines/build`

| Function | Description |
|---|---|
| `delete_build(build_api_call: ApiCall) -> None` | Delete a build (`DELETE build/builds/{id}`). |
| `delete_build_definition(project_api_call: ApiCall, definition_id: int) -> bool` | Delete a build definition (`DELETE build/definitions/{id}`). |
| `delete_build_leases(project_api_call: ApiCall, lease_ids: list[int]) -> None` | Delete retention leases (`DELETE build/retention/leases?ids=...`). |
| `delete_build_tag(build_api_call: ApiCall, tag: str) -> list[str]` | Remove a tag from a build. |
| `get_build_api_call(project_api_call: ApiCall, build_id: int) -> ApiCall` | Get the API call for a specific build run. |
| `get_build_artifact_bytes(build_api_call: ApiCall, artifact: BuildArtifact) -> bytes \| None` | Download the bytes of a build artifact. |
| `get_build_definition(project_api_call: ApiCall, definition_id: int) -> PipelineDefinitionInfo` | Return one build definition (`GET build/definitions/{id}`). |
| `get_build_details(build_api_call: ApiCall, *, expand: BuildExpand \| None = None) -> BuildDetails` | Return the top-level details of a build run. |
| `get_build_log(build_api_call: ApiCall, log_id: int) -> str` | Return the plain-text content of a build log. |
| `iter_build_artifacts(build_api_call: ApiCall) -> Iterator[BuildArtifact]` | Iterate over artifacts produced by a build. |
| `iter_build_leases(build_api_call: ApiCall) -> Iterator[BuildRetentionLease]` | Iterate over the retention leases of a build. |
| `iter_build_logs(build_api_call: ApiCall) -> Iterator[BuildLogInfo]` | Iterate over all log entries for a build. |
| `iter_build_stage_timeline_records(build_api_call: ApiCall, timeline_id: UUID, stage_name: str) -> Iterator[BuildRecordInfo]` | Iterate over the timeline records of one stage (REST `7.2-preview.1`). |
| `iter_build_tags(build_api_call: ApiCall) -> Iterator[str]` | Iterate over tags attached to a build. |
| `iter_build_work_item_ids(build_api_call: ApiCall, *, top: int = 10000) -> Iterator[WorkItemRef]` | Iterate over work items linked to a build. |
| `iter_builds(project_api_call: ApiCall, *, search_criteria: BuildSearchCriteria \| None = None) -> Iterator[BuildDetails]` | Iterate over build runs in the project. |
| `iter_pipeline_definitions(project_api_call: ApiCall, *, name_filter: str \| None = None) -> Iterator[PipelineDefinitionInfo]` | Iterate over pipeline definitions in the project. |
| `iter_timeline_records(build_api_call: ApiCall, timeline_id: UUID \| None = None) -> Iterator[BuildRecordInfo]` | Iterate over task records in the build timeline. |
| `iter_work_items_between_builds(project_api_call: ApiCall, from_build_id: int, to_build_id: int, *, top: int \| None = None) -> Iterator[WorkItemRef]` | Iterate over work items associated with builds in the range (from, to]. |
| `list_build_artifacts(build_api_call: ApiCall) -> list[BuildArtifact]` | Return all artifacts for a build as a list. |
| `list_build_leases(build_api_call: ApiCall) -> list[BuildRetentionLease]` | Return the retention leases of a build as a list. |
| `list_build_logs(build_api_call: ApiCall) -> list[BuildLogInfo]` | Return all log entries for a build as a list. |
| `list_build_tags(build_api_call: ApiCall) -> list[str]` | Return all tags for a build as a list. |
| `list_build_work_item_ids(build_api_call: ApiCall, *, top: int = 10000) -> list[WorkItemRef]` | Return all work item IDs for a build as a list. |
| `list_builds(project_api_call: ApiCall, *, search_criteria: BuildSearchCriteria \| None = None) -> list[BuildDetails]` | Return all builds matching the given criteria as a list. |
| `list_pipeline_definitions(project_api_call: ApiCall, *, name_filter: str \| None = None) -> list[PipelineDefinitionInfo]` | Return all pipeline definitions as a list. |
| `list_timeline_records(build_api_call: ApiCall, timeline_id: UUID \| None = None) -> list[BuildRecordInfo]` | Return all timeline records for a build as a list. |
| `list_work_items_between_builds(project_api_call: ApiCall, from_build_id: int, to_build_id: int, *, top: int \| None = None) -> list[WorkItemRef]` | Return all work items between two builds as a list. |
| `patch_build(build_api_call: ApiCall, status: BuildStatus) -> BuildDetails` | Update the status of a build run. |
| `patch_build_stage(build_api_call: ApiCall, stage_ref_name: str, state: BuildStageState, *, force_retry_all_jobs: bool \| None = None) -> None` | Retry or cancel one stage (`PATCH builds/{id}/stages/{refName}`). |
| `post_build(project_api_call: ApiCall, request: BuildQueueRequest) -> BuildDetails` | Queue a new build run for a pipeline definition. |
| `post_build_definition(project_api_call: ApiCall, request: BuildDefinitionCreateRequest) -> PipelineDefinitionInfo` | Create a YAML build definition (`POST build/definitions`). |
| `put_build_tag(build_api_call: ApiCall, tag: str) -> list[str]` | Add a tag to a build. |

### `pipelines/environment`

| Function | Description |
|---|---|
| `delete_environment(project_api_call: ApiCall, environment_id: int) -> None` | Delete a pipeline environment. |
| `get_environment(project_api_call: ApiCall, environment_id: int) -> EnvironmentInfo` | Return a single pipeline environment by ID. |
| `get_environment_api_call(project_api_call: ApiCall, environment_id: int) -> ApiCall` | Build an environment-scoped API call. |
| `iter_environment_checks(project_api_call: ApiCall, environment_id: int) -> Iterator[EnvironmentCheckInfo]` | Iterate over all check configurations for a pipeline environment. |
| `iter_environment_deployments(env_api_call: ApiCall, *, top: int \| None = None) -> Iterator[EnvironmentDeploymentRecord]` | Iterate over deployment records for a pipeline environment. |
| `iter_environments(project_api_call: ApiCall) -> Iterator[EnvironmentInfo]` | Iterate over all pipeline environments in a project. |
| `list_environment_checks(project_api_call: ApiCall, environment_id: int) -> list[EnvironmentCheckInfo]` | Return all check configurations for a pipeline environment as a list. |
| `list_environment_deployments(env_api_call: ApiCall, *, top: int \| None = None) -> list[EnvironmentDeploymentRecord]` | Return all deployment records for a pipeline environment as a list. |
| `list_environments(project_api_call: ApiCall) -> list[EnvironmentInfo]` | Return all pipeline environments in a project as a list. |
| `patch_check_suite(project_api_call: ApiCall, check_suite_id: str, request: CheckSuiteUpdateRequest) -> CheckSuiteInfo` | Rerun, bypass or defer one check run of a check suite. |
| `post_environment(project_api_call: ApiCall, request: EnvironmentRequest) -> EnvironmentInfo` | Create a pipeline environment. |

### `pipelines/pipeline`

| Function | Description |
|---|---|
| `get_job_api_call(project_api_call: ApiCall, hub_name: str, plan_id: UUID, timeline_id: UUID, job_id: UUID) -> ApiCall` | Get job API call. |
| `get_log_api_call(project_api_call: ApiCall, hub_name: str, plan_id: UUID, log_id: int) -> ApiCall` | Get job log API call. |
| `get_pipeline(project_api_call: ApiCall, pipeline_id: int, *, pipeline_version: int \| None = None) -> PipelineInfo` | Fetch a single pipeline by ID. |
| `get_pipeline_run(project_api_call: ApiCall, pipeline_id: int, run_id: int) -> PipelineRunInfo` | Fetch a single pipeline run by ID. |
| `get_plan_api_call(project_api_call: ApiCall, hub_name: str, plan_id: UUID) -> ApiCall` | Get plan API call. |
| `get_timeline_api_call(project_api_call: ApiCall, hub_name: str, plan_id: UUID, timeline_id: UUID) -> ApiCall` | Get timeline API call. |
| `iter_approvals(project_api_call: ApiCall, state: PipelineApprovalStatus \| None = None, *, approval_ids: list[str] \| None = None, expand: PipelineApprovalExpand \| None = None, user_ids: list[str] \| None = None, top: int \| None = None) -> Iterator[PipelineApproval]` | Iterate over pipeline approvals in the project. |
| `iter_pipeline_runs(project_api_call: ApiCall, pipeline_id: int, *, top: int \| None = None) -> Iterator[PipelineRunInfo]` | Iterate over runs for a pipeline. |
| `iter_pipelines(project_api_call: ApiCall, *, order_by: str \| None = None) -> Iterator[PipelineInfo]` | Iterate over pipelines in the project using the Pipelines REST API. |
| `iter_plan_timelines(plan_api_call: ApiCall) -> Iterator[PlanTimelineInfo]` | Iterate over the timelines of a plan. |
| `list_approvals(project_api_call: ApiCall) -> list[PipelineApproval]` | Return all pending approvals as a list. |
| `list_pipeline_runs(project_api_call: ApiCall, pipeline_id: int, *, top: int \| None = None) -> list[PipelineRunInfo]` | Return all runs for a pipeline as a list. |
| `list_pipelines(project_api_call: ApiCall, order_by: str \| None = None) -> list[PipelineInfo]` | Return all pipelines as a list. |
| `make_run_resources(branch: str) -> PipelineRunResources` | Build run resources that select the branch of the `self` repository. |
| `patch_approvals(project_api_call: ApiCall, updates: list[PipelineApprovalUpdateRequest]) -> None` | Patch one or more pipeline environment approvals. |
| `patch_pipeline_permission(project_api_call: ApiCall, resource_type: PipelineResourceType, resource_id: str, pipeline_id: int, *, authorized: bool) -> PipelineResourcePermissions` | Authorize or de-authorize a pipeline to use a protected resource. |
| `patch_timeline_records(timeline_api_call: ApiCall, payload: TimelineRecordsUpdatePayload) -> None` | Create or update timeline records. |
| `post_job_event(plan_api_call: ApiCall, payload: JobEventPayload) -> None` | This notifies the pipeline that the task has completed. |
| `post_job_feed(job_api_call: ApiCall, payload: JobFeedPayload) -> None` | Sends messages to feed of the running task. |
| `post_job_logs(log_api_call: ApiCall, message: str) -> None` | Sends messages to the log of the running task. |
| `post_new_log(plan_api_call: ApiCall, path: str) -> BuildLogInfo` | Create a new log entry in a distributed-task plan. |
| `post_pipeline_preview(project_api_call: ApiCall, pipeline_id: int, request: PipelineRunRequest \| None = None) -> PipelinePreviewInfo` | Compile a pipeline's YAML without running it. |
| `post_pipeline_run(project_api_call: ApiCall, pipeline_id: int, request: PipelineRunRequest \| None = None) -> PipelineRunInfo` | Trigger a new run of a pipeline. |
| `post_plan_timeline(plan_api_call: ApiCall, timeline_id: UUID) -> None` | Create an extra timeline in a plan. |

### `pipelines/release`

| Function | Description |
|---|---|
| `delete_release(project_api_call: ApiCall, release_id: int) -> None` | Delete a release (it cannot be restored). |
| `delete_release_definition(project_api_call: ApiCall, definition_id: int) -> None` | Delete a release definition (delete its releases first). |
| `get_release(project_api_call: ApiCall, release_id: int, *, expand: ReleaseExpands \| None = None) -> ReleaseInfo` | Return a single release including its environments. |
| `iter_release_definitions(project_api_call: ApiCall, *, search_text: str \| None = None, top: int \| None = None, expand: ReleaseDefinitionExpands \| None = None, query_order: ReleaseDefinitionQueryOrder \| None = None, path: str \| None = None, exact_name_match: bool = False) -> Iterator[ReleaseDefinitionInfo]` | Iterate over the release definitions of a project. |
| `iter_releases(project_api_call: ApiCall, *, definition_id: int \| None = None, status: ReleaseStatus \| None = None, top: int \| None = None, expand: ReleaseExpands \| None = None, created_by: str \| None = None, min_created_time: datetime \| None = None, max_created_time: datetime \| None = None, query_order: ReleaseQueryOrder \| None = None, search_text: str \| None = None, source_branch: str \| None = None) -> Iterator[ReleaseInfo]` | Iterate over the releases of a project (newest first by default). |
| `list_release_definitions(project_api_call: ApiCall, *, search_text: str \| None = None, top: int \| None = None, expand: ReleaseDefinitionExpands \| None = None, query_order: ReleaseDefinitionQueryOrder \| None = None, path: str \| None = None, exact_name_match: bool = False) -> list[ReleaseDefinitionInfo]` | Return all release definitions of a project as a list. |
| `list_releases(project_api_call: ApiCall, *, definition_id: int \| None = None, status: ReleaseStatus \| None = None, top: int \| None = None, expand: ReleaseExpands \| None = None, created_by: str \| None = None, min_created_time: datetime \| None = None, max_created_time: datetime \| None = None, query_order: ReleaseQueryOrder \| None = None, search_text: str \| None = None, source_branch: str \| None = None) -> list[ReleaseInfo]` | Return all releases of a project as a list. |
| `patch_release_environment(project_api_call: ApiCall, release_id: int, environment_id: int, request: ReleaseEnvironmentUpdate) -> ReleaseEnvironmentInfo` | Update the status of a release environment (e.g. start a deployment). |
| `post_release(project_api_call: ApiCall, request: ReleaseStartRequest) -> ReleaseInfo` | Create a release from a release definition. |

### `pipelines/secure_file`

| Function | Description |
|---|---|
| `delete_secure_file(secure_file_api_call: ApiCall) -> None` | Delete a secure file. |
| `get_secure_file(project_api_call: ApiCall, file_id: UUID) -> SecureFileInfo` | Return a single secure file by ID. |
| `get_secure_file_api_call(project_api_call: ApiCall, file_id: UUID) -> ApiCall` | Build a secure-file-scoped API call. |
| `iter_secure_files(project_api_call: ApiCall) -> Iterator[SecureFileInfo]` | Iterate over all secure files in a project. |
| `list_secure_files(project_api_call: ApiCall) -> list[SecureFileInfo]` | Return all secure files in a project as a list. |

### `pipelines/task_group`

| Function | Description |
|---|---|
| `delete_task_group(project_api_call: ApiCall, task_group_id: UUID) -> None` | Delete a task group from a project. |
| `get_task_group(project_api_call: ApiCall, task_group_id: UUID) -> TaskGroupInfo` | Fetch a single task group by ID. |
| `iter_task_groups(project_api_call: ApiCall) -> Iterator[TaskGroupInfo]` | Iterate over all task groups in a project. |
| `list_task_groups(project_api_call: ApiCall) -> list[TaskGroupInfo]` | Return all task groups in a project as a list. |
| `post_task_group(project_api_call: ApiCall, request: TaskGroupCreateRequest) -> TaskGroupInfo` | Create a new task group in a project. |
| `put_task_group(project_api_call: ApiCall, task_group_id: UUID, request: TaskGroupUpdateRequest) -> TaskGroupInfo` | Update an existing task group. |

### `pipelines/variable_group`

| Function | Description |
|---|---|
| `delete_variable_group(org_api_call: ApiCall, var_group_id: int, project_ids: list[str]) -> None` | Delete a variable group. |
| `get_variable_group_api_call(project_api_call: ApiCall, var_group_id: int) -> ApiCall` | Get the API call for a specific variable group. |
| `get_variable_group_details(variable_group_api_call: ApiCall) -> VariableGroupInfo` | Fetch the details of a single variable group by its API call. |
| `iter_variable_group_details(project_api_call: ApiCall) -> Iterator[VariableGroupInfo]` | Iterate over the variable groups of the project. |
| `list_variable_group_details(project_api_call: ApiCall) -> list[VariableGroupInfo]` | Return all variable groups for the project as a list. |
| `post_variable_group(project_api_call: ApiCall, request: VariableGroupCreateRequest) -> VariableGroupInfo` | Create a new variable group in the project. |
| `put_variable_group(variable_group_api_call: ApiCall, request: VariableGroupUpdateRequest) -> VariableGroupInfo` | Update a variable group. |

### `repos/git`

| Function | Description |
|---|---|
| `delete_git_tag(repository_api_call: ApiCall, name: str, commit_id: str) -> None` | Remove a git tag from the repository. |
| `get_annotated_tag(repository_api_call: ApiCall, object_id: str) -> AnnotatedTagInfo` | Fetch an annotated tag by its object ID. |
| `get_commit_by_id(repository_api_call: ApiCall, commit_id: str, *, search_criteria: GitCommitSearchCriteria \| None = None) -> GitCommitRef` | Return a single commit by its SHA. |
| `get_commit_diff_page(repository_api_call: ApiCall, base_commit: str, target_commit: str, *, skip: int = 0, top: int = 100) -> CommitDiffPage` | Fetch one page of file changes between two commits. |
| `get_git_acl(org_api_call: ApiCall, project_id: UUID, repo_id: UUID \| None = None) -> list[AccessControlList]` | Return the access control lists for a git repository or project. |
| `get_repository_api_call(project_api_call: ApiCall, repository_id: UUID) -> ApiCall` | Get repository API call. |
| `get_repository_commits(repository_api_call: ApiCall, search_criteria: GitCommitSearchCriteria \| None = None) -> list[GitCommitRef]` | Search commits in a repository. |
| `get_repository_info(repository_api_call: ApiCall) -> RepositoryInfo` | Return details for a single repository. |
| `get_repository_item(repository_api_call: ApiCall, path: str, version_descriptor_version: str, version_descriptor_type: VersionDescriptorType) -> GitItem \| None` | Return item metadata for a single file, or None if it does not exist. |
| `get_repository_item_bytes(repository_api_call: ApiCall, path: str, version_descriptor_version: str, version_descriptor_type: VersionDescriptorType) -> bytes \| None` | Fetch the raw bytes of a repository item. |
| `get_repository_statistics(repository_api_call: ApiCall, branch: str) -> BranchStatistics` | Return ahead/behind statistics for a branch. |
| `iter_refs(repository_api_call: ApiCall, ref_filter: GitRefFilter \| None = None) -> Iterator[GitRef]` | Iterate over git refs in a repository. |
| `iter_repository_details(project_api_call: ApiCall) -> Iterator[RepositoryInfo]` | Iterate over the repositories of the project. |
| `iter_repository_items(repository_api_call: ApiCall, scope_path: str = '/', *, branch: str \| None = None, recursion_level: RecursionLevel = 'oneLevel', version: str \| None = None, version_type: VersionDescriptorType \| None = None) -> Iterator[GitItem]` | Iterate over items at *scope_path* in the repository. |
| `iter_tags(repository_api_call: ApiCall) -> Iterator[GitRef]` | Iterate over all git tags in the repository. |
| `list_refs(repository_api_call: ApiCall, ref_filter: GitRefFilter \| None = None) -> list[GitRef]` | Return all refs matching the filter as a list. |
| `list_repository_details(project_api_call: ApiCall) -> list[RepositoryInfo]` | Return all repositories in the project as a list. |
| `list_repository_items(repository_api_call: ApiCall, scope_path: str = '/', *, branch: str \| None = None, recursion_level: RecursionLevel = 'oneLevel', version: str \| None = None, version_type: VersionDescriptorType \| None = None) -> list[GitItem]` | Return items at *scope_path* as a list. |
| `list_tags(repository_api_call: ApiCall) -> list[GitRef]` | Return all tags in the repository as a list. |
| `make_git_acl_token(project_id: UUID, repo_id: UUID \| None = None, branch: str \| None = None) -> str` | Build a git ACL token for use with the security accesscontrollists API. |
| `make_ref_update(branch: str, old_commit: str) -> GitPushRefUpdate` | Return a ref-update entry for a branch. |
| `post_annotated_tag(repository_api_call: ApiCall, request: AnnotatedTagRequest) -> AnnotatedTagInfo` | Create an annotated tag in a repository. |
| `post_git_tag(repository_api_call: ApiCall, name: str, commit_id: str) -> None` | Create a lightweight tag pointing at an existing commit. |
| `post_push(repository_api_call: ApiCall, request: GitPushRequest) -> GitPushResult` | Push one or more commits to a repository. |
| `post_repository_refs(repository_api_call: ApiCall, ref_updates: list[GitRefUpdate]) -> None` | Apply one or more ref updates (create, update, or delete branches/tags). |

### `repos/policy`

| Function | Description |
|---|---|
| `delete_policy_configuration(policy_configuration_api_call: ApiCall) -> None` | Delete a policy configuration. |
| `get_policy_configuration(policy_configuration_api_call: ApiCall) -> PolicyConfigurationInfo` | Return a single policy configuration by ID. |
| `get_policy_configuration_api_call(project_api_call: ApiCall, config_id: int) -> ApiCall` | Build a policy-configuration-scoped API call. |
| `get_policy_type(project_api_call: ApiCall, type_id: UUID) -> PolicyType` | Return a single policy type by ID. |
| `iter_policy_configurations(project_api_call: ApiCall) -> Iterator[PolicyConfigurationInfo]` | Iterate over all policy configurations in a project. |
| `iter_policy_evaluations(project_api_call: ApiCall, artifact_id: str) -> Iterator[PolicyEvaluation]` | Iterate over the policy evaluations of an artifact. |
| `iter_policy_types(project_api_call: ApiCall) -> Iterator[PolicyType]` | Iterate over all available policy types in a project. |
| `list_policy_configurations(project_api_call: ApiCall) -> list[PolicyConfigurationInfo]` | Return all policy configurations in a project as a list. |
| `list_policy_evaluations(project_api_call: ApiCall, artifact_id: str) -> list[PolicyEvaluation]` | Return the policy evaluations of an artifact as a list. |
| `list_policy_types(project_api_call: ApiCall) -> list[PolicyType]` | Return all available policy types in a project as a list. |
| `make_pull_request_policy_artifact_id(project_id: UUID \| str, pr_id: int) -> str` | Build the policy artifact ID that identifies a pull request. |
| `post_policy_configuration(project_api_call: ApiCall, request: PolicyConfigurationRequest) -> PolicyConfigurationInfo` | Create a new policy configuration in a project. |
| `put_policy_configuration(policy_configuration_api_call: ApiCall, request: PolicyConfigurationRequest) -> PolicyConfigurationInfo` | Update an existing policy configuration. |

### `repos/pull_request`

| Function | Description |
|---|---|
| `delete_pull_request_label(pr_api_call: ApiCall, label_name: str) -> None` | Remove a label from a pull request. |
| `delete_pull_request_reviewer(pr_api_call: ApiCall, reviewer_id: str) -> None` | Remove a reviewer from a pull request. |
| `get_git_cherry_pick(repository_api_call: ApiCall, cherry_pick_id: int) -> GitCherryPickResponse` | Return the current status of a git cherry-pick operation. |
| `get_git_merge(repository_api_call: ApiCall, merge_operation_id: int) -> GitMergeResponse` | Return the current status of a git merge operation. |
| `get_git_revert(repository_api_call: ApiCall, revert_id: int) -> GitRevertResponse` | Return the current status of a git revert operation. |
| `get_pull_request_api_call(project_api_call: ApiCall, repository_id: UUID, pr_id: int) -> ApiCall` | Get pull request API call. |
| `get_pull_request_by_id(api_call: ApiCall, pr_id: int) -> PullRequestResponse` | Return a pull request by its id, without knowing its repository. |
| `get_pull_request_details(pr_api_call: ApiCall, *, expand: str \| None = None) -> PullRequestResponse` | Return the full details of a single pull request. |
| `get_pull_request_iteration_changes(pr_api_call: ApiCall, iteration_id: int) -> list[PullRequestIterationChange]` | Return all file changes introduced by a specific PR iteration. |
| `get_pull_request_labels_details(pr_api_call: ApiCall) -> list[PullRequestLabel]` | Return all labels currently set on a pull request. |
| `get_pull_request_reviewers(pr_api_call: ApiCall) -> list[PullRequestReviewer]` | Return all reviewers on a pull request. |
| `get_pull_request_thread(pr_api_call: ApiCall, thread_id: int) -> PullRequestThreadResponse` | Return a single review thread by ID. |
| `iter_pull_request_commits(pr_api_call: ApiCall) -> Iterator[GitCommitRef]` | Iterate over commits included in a pull request. |
| `iter_pull_request_iteration_changes(pr_api_call: ApiCall, iteration_id: int, *, page_size: int = 2000) -> Iterator[PullRequestIterationChange]` | Iterate over the file changes of a PR iteration, following `nextSkip`. |
| `iter_pull_request_iterations(pr_api_call: ApiCall) -> Iterator[PullRequestIterationRecord]` | Iterate over the iterations (commit pushes) of a pull request. |
| `iter_pull_request_statuses(pr_api_call: ApiCall) -> Iterator[PullRequestStatusInfo]` | Iterate over status checks posted on a pull request. |
| `iter_pull_request_threads(pr_api_call: ApiCall) -> Iterator[PullRequestThreadResponse]` | Iterate over all review threads on a pull request. |
| `iter_pull_request_work_item_ids(pr_api_call: ApiCall, *, top: int = 10000) -> Iterator[WorkItemRef]` | Iterate over work items linked to a pull request. |
| `iter_pull_requests(project_api_call: ApiCall, *, search_criteria: PullRequestSearchCriteria \| None = None, expand: str \| None = None) -> Iterator[PullRequestListItem]` | Iterate over pull requests in the project matching the given criteria. |
| `list_pull_request_commits(pr_api_call: ApiCall) -> list[GitCommitRef]` | Return all commits for a pull request as a list. |
| `list_pull_request_iterations(pr_api_call: ApiCall) -> list[PullRequestIterationRecord]` | Return all iterations for a pull request as a list. |
| `list_pull_request_statuses(pr_api_call: ApiCall) -> list[PullRequestStatusInfo]` | Return all statuses for a pull request as a list. |
| `list_pull_request_threads(pr_api_call: ApiCall) -> list[PullRequestThreadResponse]` | Return all review threads for a pull request as a list. |
| `list_pull_request_work_item_ids(pr_api_call: ApiCall, *, top: int = 10000) -> list[WorkItemRef]` | Return all work item IDs linked to a pull request as a list. |
| `list_pull_requests(project_api_call: ApiCall, search_criteria: PullRequestSearchCriteria \| None = None, expand: str \| None = None) -> list[PullRequestListItem]` | Return all pull requests matching the given criteria as a list. |
| `patch_pull_request(pr_api_call: ApiCall, update: PullRequestUpdateRequest) -> PullRequestResponse` | Update fields on a pull request. |
| `patch_pull_request_thread(pr_api_call: ApiCall, thread_id: int, status: PullRequestThreadStatus) -> PullRequestThreadResponse` | Update the status of an existing PR review thread. |
| `patch_pull_request_thread_comment(pr_api_call: ApiCall, thread_id: int, comment_id: int, content: str) -> PullRequestThreadCommentResponse` | Replace the text of an existing comment in a PR review thread. |
| `post_git_cherry_pick(repository_api_call: ApiCall, request: GitCherryPickRequest) -> GitCherryPickResponse` | Create a git cherry-pick operation. |
| `post_git_merge(repository_api_call: ApiCall, request: GitMergeRequest) -> GitMergeResponse` | Create a git merge operation to test whether two commits can be merged. |
| `post_git_revert(repository_api_call: ApiCall, request: GitRevertRequest) -> GitRevertResponse` | Create a git revert operation. |
| `post_pull_request(repository_api_call: ApiCall, request: PullRequestCreateRequest) -> PullRequestResponse` | Create a new pull request. |
| `post_pull_request_label(pr_api_call: ApiCall, label_name: str) -> None` | Add a label to a pull request. |
| `post_pull_request_new_thread(pr_api_call: ApiCall, request: PullRequestThreadRequest) -> PullRequestThreadResponse` | Create a new review thread on a pull request. |
| `post_pull_request_status(pr_api_call: ApiCall, request: PullRequestStatusRequest) -> None` | Create a status item on the PR. |
| `post_pull_request_thread_comment(pr_api_call: ApiCall, thread_id: int, comment: PullRequestThreadCommentRequest) -> PullRequestThreadCommentResponse` | Add a reply comment to an existing PR review thread. |
| `put_pull_request_reviewer(pr_api_call: ApiCall, reviewer_id: str, request: PullRequestReviewerRequest) -> None` | Add or update a reviewer on a pull request. |
| `put_pull_request_reviewer_vote(pr_api_call: ApiCall, reviewer_id: str, request: PullRequestReviewerVoteRequest) -> None` | Set a reviewer's vote on a pull request. |

### `settings/hook`

| Function | Description |
|---|---|
| `delete_hook_subscription(org_api_call: ApiCall, subscription_id: UUID) -> None` | Delete a service-hooks subscription. |
| `get_hook_subscription(org_api_call: ApiCall, subscription_id: UUID) -> HookSubscriptionInfo` | Fetch a single service-hooks subscription by ID. |
| `iter_hook_publishers(org_api_call: ApiCall) -> Iterator[HookPublisherInfo]` | Iterate over all service-hooks publishers in the organisation. |
| `iter_hook_subscriptions(org_api_call: ApiCall) -> Iterator[HookSubscriptionInfo]` | Iterate over all service-hooks subscriptions in the organisation. |
| `list_hook_publishers(org_api_call: ApiCall) -> list[HookPublisherInfo]` | Return all service-hooks publishers in the organisation as a list. |
| `list_hook_subscriptions(org_api_call: ApiCall) -> list[HookSubscriptionInfo]` | Return all service-hooks subscriptions in the organisation as a list. |
| `post_hook_subscription(org_api_call: ApiCall, request: HookSubscriptionCreateRequest) -> HookSubscriptionInfo` | Create a new service-hooks subscription. |
| `put_hook_subscription(org_api_call: ApiCall, subscription_id: UUID, request: HookSubscriptionUpdateRequest) -> HookSubscriptionInfo` | Update an existing service-hooks subscription. |

### `settings/notification`

| Function | Description |
|---|---|
| `delete_notification_subscription(org_api_call: ApiCall, subscription_id: str) -> None` | Delete a notification subscription. |
| `get_notification_subscription(org_api_call: ApiCall, subscription_id: str) -> NotificationSubscription` | Fetch a single notification subscription by ID. |
| `iter_notification_subscriptions(org_api_call: ApiCall) -> Iterator[NotificationSubscription]` | Iterate over all notification subscriptions in the organisation. |
| `list_notification_subscriptions(org_api_call: ApiCall) -> list[NotificationSubscription]` | Return all notification subscriptions in the organisation as a list. |
| `patch_notification_subscription(org_api_call: ApiCall, subscription_id: str, body: NotificationSubscriptionUpdate) -> NotificationSubscription` | Update an existing notification subscription via PATCH. |
| `post_notification_subscription(org_api_call: ApiCall, body: NotificationSubscriptionCreate) -> NotificationSubscription` | Create a new notification subscription. |

### `settings/service_endpoint`

| Function | Description |
|---|---|
| `delete_service_endpoint(project_api_call: ApiCall, endpoint_id: UUID, project_ids: list[str]) -> None` | Delete a service endpoint from one or more projects. |
| `get_service_endpoint(project_api_call: ApiCall, endpoint_id: UUID) -> ServiceEndpointInfo` | Fetch a single service endpoint by ID. |
| `iter_service_endpoints(project_api_call: ApiCall) -> Iterator[ServiceEndpointInfo]` | Iterate over all service endpoints in a project. |
| `list_service_endpoints(project_api_call: ApiCall) -> list[ServiceEndpointInfo]` | Return all service endpoints in a project as a list. |
| `patch_service_endpoint_share(org_api_call: ApiCall, endpoint_id: UUID, project_references: list[ServiceEndpointProjectReference]) -> None` | Share a service endpoint with additional projects. |
| `post_service_endpoint(org_api_call: ApiCall, request: ServiceEndpointCreateRequest) -> ServiceEndpointInfo` | Create a new service endpoint. |
| `put_service_endpoint(org_api_call: ApiCall, endpoint_id: UUID, request: ServiceEndpointUpdateRequest) -> ServiceEndpointInfo` | Update an existing service endpoint. |

### `test/test_results`

| Function | Description |
|---|---|
| `delete_test_run(project_api_call: ApiCall, run_id: int) -> None` | Delete a test run with its results. |
| `get_code_coverage(project_api_call: ApiCall, build_id: int) -> CodeCoverageSummary` | Read the coverage summary stored for a build. |
| `get_test_attachment_bytes(project_api_call: ApiCall, run_id: int, attachment_id: int, *, result_id: int \| None = None) -> bytes` | Download the content of a run or result attachment. |
| `get_test_result(project_api_call: ApiCall, run_id: int, result_id: int) -> TestResultInfo` | Read one result. |
| `get_test_results_api_call(project_api_call: ApiCall) -> ApiCall` | Return the call for the test-results service of a project. |
| `get_test_run(project_api_call: ApiCall, run_id: int) -> TestRunInfo` | Read one run. |
| `iter_build_test_runs(project_api_call: ApiCall, build_id: int) -> Iterator[TestRunInfo]` | Iterate over the test runs of a build. |
| `iter_project_test_runs(project_api_call: ApiCall, *, top: int \| None = None, state: TestRunState \| None = None) -> Iterator[TestRunInfo]` | Iterate over the test runs of a project, regardless of build. |
| `iter_test_result_attachments(project_api_call: ApiCall, run_id: int, result_id: int) -> Iterator[TestAttachmentInfo]` | Iterate over the attachments of one result. |
| `iter_test_results(project_api_call: ApiCall, run_id: int, *, page_size: int = 1000) -> Iterator[TestResultInfo]` | Iterate over the results of a run, page by page. |
| `iter_test_run_attachments(project_api_call: ApiCall, run_id: int) -> Iterator[TestAttachmentInfo]` | Iterate over the attachments of a whole run. |
| `list_build_test_runs(project_api_call: ApiCall, build_id: int) -> list[TestRunInfo]` | List the test runs of a build. |
| `list_project_test_runs(project_api_call: ApiCall, *, top: int \| None = None, state: TestRunState \| None = None) -> list[TestRunInfo]` | List the test runs of a project, regardless of build. |
| `list_test_results(project_api_call: ApiCall, run_id: int) -> list[TestResultInfo]` | List every result of a run. |
| `make_attachment_request(file_name: str, content: bytes, *, attachment_type: TestAttachmentType = 'GeneralAttachment', comment: str \| None = None) -> TestAttachmentRequest` | Build an attachment request from raw bytes (base64-encodes them). |
| `patch_test_results(project_api_call: ApiCall, run_id: int, updates: list[TestResultUpdate]) -> list[TestResultRef]` | Update existing results (outcome, comment, linked bugs). |
| `patch_test_run(project_api_call: ApiCall, run_id: int, request: TestRunUpdate) -> TestRunInfo` | Update a run, e.g. `state=Completed` to close it. |
| `post_code_coverage(test_results_api_call: ApiCall, build_id: int, stats: list[CodeCoverageStats]) -> None` | Store the coverage figures (header percentage and Details table) of a build. |
| `post_file_coverage(test_results_api_call: ApiCall, build_id: int, files: list[FileCoverage]) -> str` | Upload the per-file line coverage that fills the Files/Details tabs. |
| `post_test_result_attachment(project_api_call: ApiCall, run_id: int, result_id: int, request: TestAttachmentRequest) -> int` | Attach a file to one result (listed in the detail pane's Attachments sub-tab). |
| `post_test_results(project_api_call: ApiCall, run_id: int, results: list[TestResultCreate]) -> list[TestResultRef]` | Add results to a run. |
| `post_test_run(project_api_call: ApiCall, request: TestRunCreate) -> TestRunInfo` | Create a test run for a build. |
| `post_test_run_attachment(project_api_call: ApiCall, run_id: int, request: TestAttachmentRequest) -> int` | Attach a file to a whole run. |
| `publish_code_coverage(project_api_call: ApiCall, build_id: int, files: list[FileCoverage], *, label: str = 'line') -> None` | Write the coverage of a build the way `PublishCodeCoverageResults@2` does. |

---

## Models

305 public Pydantic models in `pyado.raw`.  Field names are `snake_case`; the wire name is the camelCase alias (set `by_alias=True` when dumping).  A field shown with `= None` or a default is optional; a field without one is required.

### `_core/_core`

**`ApiCall`** - Class to call Azure DevOps APIs.

`session: Session = <factory>`, `parameters: dict[str, int | str | bool] = {}`, `timeout: int = 10`, `url: HttpUrl`

**`JsonPatchAdd`** - Type to store JSON patch information to add data.

`op: Literal['add'] = 'add'`, `path: str`, `value: Any`

**`JsonPatchRemove`** - Type to store JSON patch information to remove data.

`op: Literal['remove'] = 'remove'`, `path: str`

### `boards/board`

**`BoardColumn`** - A board column.

`id: str | None = None`, `name: str`, `item_limit: int | None = None`, `state_mappings: dict[str, str] = <factory>`, `is_split: bool | None = None`, `description: str | None = None`, `column_type: BoardColumnType`

**`BoardInfo`** - A board as listed for a team.

`id: str`, `name: str`, `url: str | None = None`

**`BoardRow`** - A board swimlane (the default lane has a null name and colour).

`id: str | None = None`, `name: str | None = None`, `color: str | None = None`

**`CardField`** - A field shown on a card.

`field_identifier: str`, `display_format: str | None = None`, `show_empty_fields: bool | None = None`

**`CardSettings`** - Card layout: work item type name -> fields shown on its cards.

`cards: dict[str, list[CardField]] = <factory>`

### `boards/team`

**`TeamInfo`** - An Azure DevOps team within a project.

`id: str`, `name: str`, `description: str | None = None`, `url: str | None = None`

**`TeamMember`** - A single member of an Azure DevOps team.

`identity: _IdentityRef`, `is_team_admin: bool = False`

### `boards/team_settings`

**`TeamSettings`** - Team settings of the Work API.

`backlog_iteration: TeamIterationRef | None = None`, `bugs_behavior: BugsBehavior | None = None`, `working_days: list[WorkingDay] = <factory>`, `backlog_visibilities: dict[str, bool] = <factory>`, `default_iteration: TeamIterationRef | None = None`, `default_iteration_macro: str | None = None`, `url: str | None = None`

**`TeamSettingsPatch`** - Partial update of team settings; unassigned fields are not sent.

`backlog_iteration: str | None = None`, `bugs_behavior: BugsBehavior | None = None`, `working_days: list[WorkingDay] | None = None`, `backlog_visibilities: dict[str, bool] | None = None`, `default_iteration: str | None = None`, `default_iteration_macro: str | None = None`

### `boards/test_plan`

**`TestCaseAddRequest`** - Request item to add an existing Test Case work item to a suite.

`work_item: _TestCaseRef`, `point_assignments: list[_TestPointAssignmentRequest] | None = None`

**`TestCaseInfo`** - A test case within a suite.

`work_item: TestCaseWorkItem`, `point_assignments: list[TestPointAssignment] = <factory>`

**`TestCaseWorkItem`** - Work item backing a test case.

`id: int`, `name: str | None = None`, `work_item_fields: list[dict[str, Any]] = <factory>`

**`TestConfigurationRef`** - Reference to a test configuration.

`id: int`, `name: str | None = None`

**`TestPlanCreateRequest`** - Request body to create a test plan.

`name: str`, `area_path: str | None = None`, `iteration: str | None = None`, `description: str | None = None`, `start_date: datetime | None = None`, `end_date: datetime | None = None`

**`TestPlanInfo`** - A test plan as returned by the Test Plan API.

`id: int`, `name: str`, `area: _TestPlanNode | None = None`, `area_path: str | None = None`, `iteration: str | None = None`, `start_date: datetime | None = None`, `end_date: datetime | None = None`, `state: str | None = None`, `description: str | None = None`, `revision: int | None = None`, `owner: _TestPlanIdentity | None = None`, `root_suite: TestSuiteRef | None = None`

**`TestPointAssignment`** - Assignment of a test case to a configuration and tester.

`id: int | None = None`, `configuration: TestConfigurationRef | None = None`, `tester: _TestPlanIdentity | None = None`

**`TestSuiteCreateRequest`** - Request body to create a test suite below `parent_suite`.

`suite_type: TestSuiteType = 'staticTestSuite'`, `name: str`, `parent_suite: TestSuiteRef`, `requirement_id: int | None = None`, `query_string: str | None = None`

**`TestSuiteInfo`** - A test suite as returned by the Test Plan API.

`id: int`, `name: str`, `suite_type: str | None = None`, `revision: int | None = None`, `has_children: bool = False`, `parent_suite: TestSuiteRef | None = None`, `plan: TestSuiteRef | None = None`, `children: list[TestSuiteInfo] = <factory>`, `last_updated_date: datetime | None = None`

**`TestSuiteRef`** - Lightweight reference to a test suite (id and name).

`id: int`, `name: str | None = None`

### `boards/work_item`

**`ClassificationNode`** - A classification node as returned by the ADO API.

`id: int`, `identifier: str | None = None`, `name: str`, `path: str | None = None`, `structure_type: ClassificationNodeType | None = None`, `has_children: bool | None = None`, `attributes: ClassificationNodeAttributes | None = None`, `children: list[ClassificationNode] | None = None`, `url: AnyUrl | None = None`

**`ClassificationNodeAttributes`** - Date attributes of a classification node (sprint iteration).

`start_date: str | None = None`, `finish_date: str | None = None`

**`ClassificationNodePatchRequest`** - Request body for patching a classification node (rename and/or date update).

`name: str | None = None`, `attributes: ClassificationNodeAttributes | None = None`

**`ClassificationNodeRequest`** - Request body for creating a classification node.

`name: str`, `attributes: ClassificationNodeAttributes | None = None`

**`DestroyedAttachment`** - Result of permanently deleting a work item attachment.

`attachment: WorkItemAttachmentRef | None = None`, `affected_work_items: list[WorkItemRef] = <factory>`

**`EmailRecipients`** - Recipient list of a work item mail (`to` / `cc` / `reply_to`).

`tf_ids: list[UUID] = <factory>`, `email_addresses: list[str] = <factory>`, `unresolved_entity_ids: list[UUID] = <factory>`

**`SprintIterationAttributes`** - Type to store sprint attribute information.

`start_date: datetime | None = None`, `finish_date: datetime | None = None`, `timeframe: SprintIterationTimeframe | None = None`

**`SprintIterationInfo`** - Type to store sprint information.

`id: UUID`, `name: str`, `path: str`, `attributes: SprintIterationAttributes | None = None`, `url: AnyUrl | None = None`

**`TeamFieldSettings`** - Team area-path configuration: the default path plus all assigned paths.

`default_value: str | None = None`, `values: list[TeamFieldValue] = <factory>`

**`TeamFieldValue`** - A single team area-path field value.

`value: str`, `include_children: bool`

**`WorkItemAttachmentRef`** - A reference to a file attachment uploaded to ADO.

`id: str`, `url: AnyUrl`

**`WorkItemBatchRequest`** - Request body for fetching a batch of work items.

`ids: list[int]`, `fields: list[str] | None = None`, `expand: WorkItemExpand | None = None`

**`WorkItemComment`** - A single comment on a work item.

`id: int`, `text: str`, `created_by: _IdentityRef | None = None`, `modified_by: _IdentityRef | None = None`, `created_date: datetime`, `modified_date: datetime`, `is_deleted: bool = False`, `format: TextFormat | None = None`

**`WorkItemFieldInfo`** - A field definition associated with a work item type.

`name: str`, `reference_name: str`, `field_type: WorkItemFieldType | None = None`, `read_only: bool = False`, `required: bool = False`, `default_value: str | None = None`

**`WorkItemInfo`** - Type to store work item details.

`id: int`, `rev: int | None = None`, `url: AnyUrl | None = None`, `fields: dict[str, Any]`, `relations: list[WorkItemRelation] = <factory>`

**`WorkItemMailMessage`** - The `message` part of `POST wit/sendMail`.

`subject: str`, `body: str`, `to: EmailRecipients`, `cc: EmailRecipients = <factory>`, `reply_to: EmailRecipients = <factory>`, `in_reply_to: str = ''`, `message_id: str = ''`

**`WorkItemMailRequest`** - Request body of `POST wit/sendMail`.

`message: WorkItemMailMessage`, `ids: list[int] = <factory>`, `wiql: str = ''`, `fields: list[str] = <factory>`, `sort_fields: list[str] = <factory>`, `persistence_id: str = ''`, `temp_query_id: str = ''`, `project_id: str = ''`

**`WorkItemQuery`** - A saved query or query folder returned by the WIT queries endpoint.

`id: str`, `name: str`, `path: str | None = None`, `is_folder: bool = False`, `has_children: bool = False`, `children: list[WorkItemQuery] = <factory>`, `wiql: str | None = None`, `query_type: WorkItemQueryType | None = None`

**`WorkItemRef`** - A work item reference as returned by build and PR workitems endpoints.

`id: int`, `url: AnyUrl | None = None`

**`WorkItemRelation`** - Type to store work item relationships.

`rel: str`, `url: str`, `attributes: dict[str, Any] | None = None`

**`WorkItemStateInfo`** - A single state definition for a work item type.

`name: str`, `color: str | None = None`, `state_category: WorkItemStateCategory | None = None`, `order: int | None = None`

**`WorkItemTypeCategoryInfo`** - A work item type category (e.g. `Requirements`, `Tasks`).

`name: str`, `reference_name: str`, `default_work_item_type: WorkItemTypeInfo | None = None`, `work_item_types: list[WorkItemTypeInfo] = <factory>`

**`WorkItemTypeIcon`** - Icon descriptor for a work item type.

`id: str`, `url: str`

**`WorkItemTypeInfo`** - Minimal representation of a work item type in a project process.

`name: str`, `reference_name: str = ''`, `description: str = ''`, `color: str | None = None`, `icon: WorkItemTypeIcon | None = None`, `is_disabled: bool = False`

### `core/audit`

**`AuditLogEntry`** - A decorated audit log entry.

`id: str`, `action_id: str`, `timestamp: datetime`, `correlation_id: str | None = None`, `activity_id: str | None = None`, `actor_display_name: str | None = None`, `actor_upn: str | None = None`, `actor_user_id: str | None = None`, `authentication_mechanism: str | None = None`, `scope_type: str | None = None`, `scope_display_name: str | None = None`, `scope_id: str | None = None`, `project_id: str | None = None`, `project_name: str | None = None`, `ip_address: str | None = None`, `user_agent: str | None = None`, `data: dict[str, Any] = <factory>`, `details: str | None = None`, `area: str | None = None`, `category: str | None = None`, `category_display_name: str | None = None`

**`AuditStreamCreateRequest`** - Request body to create an audit stream.

`consumer_type: str`, `consumer_inputs: dict[str, str]`, `display_name: str | None = None`

**`AuditStreamInfo`** - An audit stream (export of audit events to an external consumer).

`id: int`, `consumer_type: str`, `display_name: str | None = None`, `consumer_inputs: dict[str, Any] = <factory>`, `status: int | str | None = None`, `status_reason: str | None = None`, `created_time: str | None = None`, `updated_time: str | None = None`

### `core/identity`

**`AccessLevel`** - License / access-level information for a user entitlement.

`licensing_source: str | None = None`, `account_license_type: str | None = None`, `msdn_license_type: str | None = None`, `license_display_name: str | None = None`, `status: str | None = None`, `status_message: str | None = None`, `assignment_source: str | None = None`

**`GraphGroup`** - A graph group record returned by the vssps graph/groups endpoint.

`display_name: str`, `descriptor: str`, `principal_name: str`, `description: str | None = None`, `origin: str | None = None`, `origin_id: str | None = None`, `mail_address: str | None = None`, `subject_kind: str`

**`GraphMembership`** - A graph membership record linking a member to a container group.

`container_descriptor: str`, `member_descriptor: str`

**`GraphUser`** - A graph user record returned by the vssps graph/users endpoint.

`descriptor: str`, `display_name: str`, `subject_kind: str`, `principal_name: str | None = None`, `mail_address: str | None = None`, `origin: str | None = None`, `origin_id: str | None = None`, `is_deleted_in_origin: bool = False`

**`IdentityInfo`** - An identity record returned by the vssps identities endpoint.

`id: str`, `provider_display_name: str`, `descriptor: str | None = None`, `subject_descriptor: str | None = None`, `is_active: bool = True`, `is_container: bool = False`, `members: list[str] = <factory>`, `member_of: list[str] = <factory>`

**`PersonalAccessToken`** - A personal access token as listed by the token admin API.

`display_name: str | None = None`, `authorization_id: str | None = None`, `scope: str | None = None`, `valid_from: datetime | None = None`, `valid_to: datetime`

**`UserEntitlement`** - A user entitlement record pairing a graph user with an access level.

`id: UUID`, `user: GraphUser`, `access_level: AccessLevel | None = None`

**`UserEntitlementCreateRequest`** - Request body for creating a new user entitlement.

`user: GraphUser`, `access_level: AccessLevel`

### `core/process`

**`ProcessBehaviorCreateRequest`** - Request body for creating a behavior in a process.

`name: str`, `reference_name: str | None = None`, `color: str | None = None`, `description: str | None = None`

**`ProcessBehaviorField`** - A field reference on a process behavior.

`name: str | None = None`, `reference_name: str | None = None`, `default_value: str | None = None`

**`ProcessBehaviorInfo`** - A behavior (portfolio backlog level) defined in a process.

`reference_name: str`, `name: str`, `color: str | None = None`, `description: str = ''`, `rank: int | None = None`, `fields: list[ProcessBehaviorField] = <factory>`

**`ProcessBehaviorUpdateRequest`** - Request body for updating a behavior in a process.

`name: str | None = None`, `color: str | None = None`, `description: str | None = None`

**`ProcessCreateRequest`** - Request body for creating an inherited process template.

`name: str`, `parent_process_type_id: UUID`, `description: str | None = None`, `reference_name: str | None = None`

**`ProcessDetail`** - Composite process detail gathered from all process sub-resources.

`type_id: UUID`, `name: str`, `description: str = ''`, `reference_name: str | None = None`, `parent_process_type_id: str | None = None`, `is_enabled: bool = True`, `customization_type: ProcessType | None = None`, `is_default: bool = False`, `work_item_types: list[ProcessWITInfo] = <factory>`, `behaviors: list[ProcessBehaviorInfo] = <factory>`, `project_fields: list[ProjectFieldInfo] = <factory>`

**`ProcessUpdateRequest`** - Request body for updating a process template.

`name: str | None = None`, `description: str | None = None`, `is_default: bool | None = None`, `is_enabled: bool | None = None`

**`ProcessWITInfo`** - A work item type as returned by the process API.

`reference_name: str`, `name: str`, `description: str = ''`, `color: str | None = None`, `icon: str | None = None`, `is_disabled: bool = False`, `states: list[ProcessWorkItemState] = <factory>`, `rules: list[ProcessWorkItemRule] = <factory>`, `fields: list[ProcessWorkItemField] = <factory>`

**`ProcessWorkItemField`** - A field entry on a work item type in a process.

`name: str | None = None`, `reference_name: str | None = None`, `field_type: WorkItemFieldType | None = None`, `is_required: bool = False`, `is_read_only: bool = False`, `default_value: str | None = None`, `help_text: str | None = None`, `allowed_values: list[str] | None = None`

**`ProcessWorkItemRule`** - A workflow rule on a work item type in a process.

`id: str | None = None`, `name: str | None = None`, `is_system: bool = False`, `is_disabled: bool = False`, `conditions: list[ProcessWorkItemTypeRuleCondition] = <factory>`, `actions: list[ProcessWorkItemTypeRuleAction] = <factory>`

**`ProcessWorkItemState`** - A work item type state as returned by the process states API.

`name: str`, `state_category: WorkItemStateCategory | None = None`, `id: str | None = None`, `color: str | None = None`, `url: str | None = None`

**`ProcessWorkItemTypeCreateRequest`** - Request body for creating a work item type in a process.

`name: str`, `reference_name: str | None = None`, `description: str | None = None`, `color: str | None = None`, `icon: str | None = None`

**`ProcessWorkItemTypeFieldAddRequest`** - Request body for adding a field to a work item type in a process.

`reference_name: str`, `default_value: str | None = None`, `is_required: bool = False`, `is_read_only: bool = False`, `allowed_values: list[str] = <factory>`

**`ProcessWorkItemTypeFieldUpdateRequest`** - Request body for updating a field on a work item type in a process.

`default_value: str | None = None`, `is_required: bool | None = None`, `is_read_only: bool | None = None`, `allowed_values: list[str] | None = None`

**`ProcessWorkItemTypeRuleAction`** - An action clause in a work item type rule.

`action_type: str | None = None`, `target_field: str | None = None`, `value: str | None = None`

**`ProcessWorkItemTypeRuleCondition`** - A condition clause in a work item type rule.

`condition_type: str | None = None`, `field: str | None = None`, `value: str | None = None`

**`ProcessWorkItemTypeRuleCreateRequest`** - Request body for creating a rule on a work item type.

`name: str`, `conditions: list[ProcessWorkItemTypeRuleCondition] = <factory>`, `actions: list[ProcessWorkItemTypeRuleAction] = <factory>`, `is_disabled: bool = False`

**`ProcessWorkItemTypeRuleUpdateRequest`** - Request body for updating a rule on a work item type.

`name: str | None = None`, `conditions: list[ProcessWorkItemTypeRuleCondition] | None = None`, `actions: list[ProcessWorkItemTypeRuleAction] | None = None`, `is_disabled: bool | None = None`

**`ProcessWorkItemTypeStateCreateRequest`** - Request body for creating a state on a work item type.

`name: str`, `color: str`, `state_category: WorkItemStateCategory | None = None`, `order: int | None = None`

**`ProcessWorkItemTypeStateUpdateRequest`** - Request body for updating a state on a work item type.

`name: str | None = None`, `color: str | None = None`, `state_category: WorkItemStateCategory | None = None`, `order: int | None = None`

**`ProcessWorkItemTypeUpdateRequest`** - Request body for updating a work item type in a process.

`name: str | None = None`, `description: str | None = None`, `color: str | None = None`, `icon: str | None = None`, `is_disabled: bool | None = None`

**`ProjectFieldInfo`** - A field definition at project scope.

`name: str`, `reference_name: str`, `field_type: WorkItemFieldType | None = None`, `read_only: bool = False`, `can_sort_by: bool = False`, `is_queryable: bool = False`, `is_identity: bool = False`

### `core/profile`

**`ConnectionData`** - Response from `GET /_apis/connectionData`.

`authenticated_user: ConnectionDataIdentity`

**`ConnectionDataIdentity`** - Minimal identity record returned inside the connectionData response.

`id: str`, `provider_display_name: str`, `subject_descriptor: str | None = None`

**`UserProfile`** - Type to store Azure DevOps user profile details.

`id: str`, `display_name: str`, `email_address: str`, `public_alias: str`

### `core/project`

**`ProjectInfo`** - Type to store project details.

`id: UUID`, `name: str`, `description: str | None = None`, `url: Optional[Annotated[HttpUrl, UrlConstraints(max_length=2048, allowed_schemes=['https'], host_required=None, default_host=None, default_port=None, default_path=None, preserve_empty_path=None)]] = None`, `state: ProjectState`, `revision: int`, `visibility: ProjectVisibility`, `last_update_time: datetime`, `default_team: _ProjectDefaultTeam | None = None`, `capabilities: _ProjectCapabilities | None = None`

### `core/search`

**`CodeSearchRequest`** - Request body for the ADO code search API.

`search_text: str`, `skip: int = 0`, `top: int = 25`, `filters: dict[str, list[str]] | None = None`, `order_by: list[SearchSortOption] | None = None`, `include_facets: bool = False`, `include_snippet: bool = False`

**`CodeSearchResponse`** - Response from the code search API.

`count: int = 0`, `results: list[CodeSearchResult] = <factory>`

**`CodeSearchResult`** - A single result from the code search API.

`file_name: str = ''`, `path: str = ''`, `project: _SearchProjectRef = <factory>`, `repository: _SearchRepositoryRef = <factory>`, `versions: list[_SearchVersion] = <factory>`, `matches: dict[str, Any] = <factory>`, `content_id: str = ''`

**`PackageSearchResponse`** - Response from the package search API.

`count: int = 0`, `results: list[PackageSearchResult] = <factory>`

**`PackageSearchResult`** - A single result from the package search API.

`name: str = ''`, `description: str = ''`, `views: list[_PackageView] = <factory>`, `versions: list[_PackageVersion] = <factory>`, `feeds: list[_PackageFeed] = <factory>`, `protocol_type: str = ''`

**`SearchFacetResult`** - A single facet bucket in a search response.

`name: str`, `id: str`, `result_count: int = 0`

**`SearchRequest`** - Shared request body for all ADO search APIs.

`search_text: str`, `skip: int = 0`, `top: int = 25`, `filters: dict[str, list[str]] | None = None`, `order_by: list[SearchSortOption] | None = None`, `include_facets: bool = False`

**`SearchResponse`** - Shared response shape for all ADO search APIs.

`count: int = 0`, `results: list[~_ResultT] = <factory>`

**`SearchSortOption`** - Sort option for search requests.

`field: str`, `sort_order: str = 'ASC'`

**`WikiSearchResponse`** - Response from the wiki search API.

`count: int = 0`, `results: list[WikiSearchResult] = <factory>`

**`WikiSearchResult`** - A single result from the wiki search API.

`file_name: str = ''`, `path: str = ''`, `project: _SearchProjectRef = <factory>`, `wiki: _SearchWikiRef = <factory>`, `hits: list[_SearchHit] = <factory>`, `collection: _SearchCollectionRef = <factory>`

**`WorkItemSearchResponse`** - Response from the work item search API.

`count: int = 0`, `results: list[WorkItemSearchResult] = <factory>`

**`WorkItemSearchResult`** - A single result from the work item search API.

`fields: dict[str, str] = <factory>`, `hits: list[_SearchHit] = <factory>`, `url: str | None = None`

### `core/security`

**`AceEntry`** - A single access control entry granting or denying permissions.

`descriptor: str`, `allow: int = 0`, `deny: int = 0`, `extended_info: AceExtendedInfo | None = None`

**`AceExtendedInfo`** - Effective and inherited permission bits (`includeExtendedInfo`).

`effective_allow: int | None = None`, `effective_deny: int | None = None`, `inherited_allow: int | None = None`, `inherited_deny: int | None = None`

**`NamespaceAcl`** - The ACL stored at one security token.

`token: str`, `inherit_permissions: bool = True`, `aces: list[AceEntry] = <factory>`

**`SecurityNamespaceAction`** - One permission bit of a security namespace.

`bit: int`, `name: str`, `display_name: str | None = None`

**`SecurityNamespaceInfo`** - A security namespace and the permission bits it defines.

`namespace_id: str`, `name: str`, `display_name: str | None = None`, `separator_value: str | None = None`, `read_permission: int | None = None`, `write_permission: int | None = None`, `actions: list[SecurityNamespaceAction] = <factory>`

### `overview/dashboard`

**`DashboardInfo`** - Minimal representation of an ADO team dashboard.

`id: UUID`, `name: str`, `description: str = ''`, `etag: str | None = None`, `widgets: list[WidgetInfo] = <factory>`

**`WidgetInfo`** - A widget on an ADO dashboard.

`id: UUID`, `name: str`, `type_id: str = ''`, `position: _WidgetPosition | None = None`, `size: _WidgetSize | None = None`

### `overview/wiki`

**`WikiInfo`** - Minimal representation of an ADO wiki.

`id: UUID`, `name: str`, `type: WikiType | None = None`, `project_id: str | None = None`, `repository_id: str | None = None`, `mapped_path: str | None = None`

**`WikiPage`** - A page in an ADO wiki.

`id: int | None = None`, `path: str | None = None`, `order: int | None = None`, `is_parent_page: bool = False`, `sub_pages: list[WikiPage] = <factory>`

**`WikiPageAttachment`** - An attachment reference for a wiki page.

`name: str`

**`WikiPageDetail`** - A wiki page returned by the get-page or put-page endpoint.

`id: int | None = None`, `path: str | None = None`, `order: int | None = None`, `is_parent_page: bool = False`, `sub_pages: list[WikiPage] = <factory>`, `content: str | None = None`, `git_item_path: str | None = None`, `remote_url: str | None = None`, `version: int | None = None`

### `pipelines/agent`

**`AgentInfo`** - Minimal representation of an agent within a pool.

`id: int`, `name: str`, `status: str | None = None`, `os_description: str | None = None`, `version: str | None = None`, `created_on: datetime | None = None`

**`AgentPoolInfo`** - Minimal representation of an ADO agent pool.

`id: int`, `name: str`, `is_hosted: bool = False`, `pool_type: str | None = None`, `size: int = 0`

**`AgentPoolRef`** - Pool reference embedded in an agent queue response.

`id: int`, `name: str`, `is_hosted: bool = False`

**`AgentQueueInfo`** - Minimal representation of a project-scoped agent queue.

`id: int`, `name: str`, `pool: AgentPoolRef | None = None`

### `pipelines/agent_protocol`

**`AgentAccessToken`** - OAuth token response for an agent.

`access_token: str`, `expires_in: int = 3600`, `token_type: str | None = None`

**`AgentAuthorization`** - Authorization block of an agent (request and response share it).

`public_key: AgentPublicKey`, `client_id: UUID | None = None`, `authorization_url: Optional[Annotated[HttpUrl, UrlConstraints(max_length=2048, allowed_schemes=['https'], host_required=None, default_host=None, default_port=None, default_path=None, preserve_empty_path=None)]] = None`

**`AgentJobRequestMessage`** - Decrypted `PipelineAgentJobRequest` message (key fields only).

`request_id: int`, `job_id: UUID`, `job_name: str | None = None`, `lock_token: UUID | None = None`, `locked_until: datetime | None = None`, `plan: dict[str, Any] | None = None`, `timeline: dict[str, Any] | None = None`, `steps: list[dict[str, Any]] = <factory>`, `variables: dict[str, Any] = <factory>`, `resources: dict[str, Any] | None = None`

**`AgentMessage`** - A message taken from the pool queue; `body` is still encrypted.

`message_id: int`, `message_type: str`, `iv: str | None = None`, `body: str | None = None`

**`AgentPublicKey`** - RSA public key as sent to the server (big-endian, base64).

`exponent: str`, `modulus: str`

**`AgentRegistration`** - Agent as returned by registration, including its OAuth identity.

`id: int`, `name: str`, `status: str | None = None`, `os_description: str | None = None`, `version: str | None = None`, `created_on: datetime | None = None`, `authorization: AgentAuthorization | None = None`

**`AgentSessionInfo`** - An open message session.

`session_id: UUID`, `encryption_key: SessionEncryptionKey | None = None`, `owner_name: str | None = None`

**`SessionEncryptionKey`** - AES session key, RSA-wrapped to the agent's public key when encrypted.

`encrypted: bool`, `value: str`

**`TaskAgentJobRequest`** - Server-side record of a job request (lock, timing and result).

`request_id: int`, `locked_until: datetime | None = None`, `finish_time: datetime | None = None`, `result: str | None = None`

### `pipelines/attachment`

**`ArtifactLinkRequest`** - Request body that associates a container path with a build as an artifact.

`name: str`, `resource: ArtifactLinkResource`

**`ArtifactLinkResource`** - The `resource` part of a build artifact that points into a container.

`type: str = 'Container'`, `data: str`, `properties: dict[str, str] = <factory>`

**`BuildAttachmentInfo`** - A timeline attachment of a build (for example a task summary).

`name: str`, `links: _AttachmentLinkSet | None = None`

**`ContainerItem`** - A file or folder in a build file container.

`container_id: int | None = None`, `path: str`, `item_type: str`, `file_length: int | None = None`

**`RecordAttachment`** - An attachment as returned after it was stored on a timeline record.

`name: str`, `type: str | None = None`, `record_id: str | None = None`

### `pipelines/build`

**`BuildArtifact`** - An artifact produced by a build.

`id: int`, `name: str`, `source: str | None = None`, `resource: BuildArtifactResource`

**`BuildArtifactResource`** - The downloadable resource backing a build artifact.

`type: str`, `url: str`, `download_url: str | None = None`, `data: str | None = None`

**`BuildAttemptInfo`** - Type to store build attempt details.

`attempt: int`, `timeline_id: UUID`, `record_id: UUID`

**`BuildDefinitionCreateRequest`** - Request body for creating a YAML build definition.

`name: str`, `path: str = '\\'`, `type: PipelineDefinitionType = 'build'`, `queue: BuildDefinitionQueue`, `process: BuildDefinitionProcess`, `repository: BuildDefinitionRepository`, `triggers: list[dict[str, object]] = <factory>`

**`BuildDefinitionProcess`** - Process section of a build definition.

`type: int = 2`, `yaml_filename: str`

**`BuildDefinitionQueue`** - Agent queue reference of a build definition (`queue.id`).

`id: int`

**`BuildDefinitionRepository`** - Repository section of a build definition.

`id: str`, `name: str`, `type: str = 'TfsGit'`, `default_branch: str`, `properties: dict[str, str] = <factory>`

**`BuildDetails`** - Type to store top-level build (pipeline run) details.

`id: int`, `build_number: str`, `status: BuildStatus`, `result: BuildResult | None = None`, `queue_time: datetime | None = None`, `start_time: datetime | None = None`, `finish_time: datetime | None = None`, `last_changed_date: datetime | None = None`, `source_branch: str`, `source_version: str`, `definition: _BuildDefinitionRef`, `requested_by: _IdentityRef`, `requested_for: _IdentityRef | None = None`, `reason: BuildReason | None = None`, `priority: BuildPriority | None = None`, `url: str | None = None`, `tags: list[str] = <factory>`, `parameters: str | None = None`, `repository: _BuildRepository | None = None`, `project: ProjectInfo | None = None`, `trigger_info: dict[str, str] | None = None`, `orchestration_plan: _BuildOrchestrationPlan | None = None`, `logs: BuildLogInfo | None = None`, `deleted: bool = False`, `queue_position: int | None = None`, `retained_by_release: bool = False`

**`BuildIssue`** - Type for build message issues.

`category: str | None = None`, `data: dict[str, str] | None = None`, `message: str`, `type: BuildIssueType`

**`BuildLogInfo`** - Type to store build log details.

`id: int`, `log_type: BuildLogType`, `url: HttpUrl`, `line_count: int | None = None`, `created_on: datetime | None = None`, `last_changed_on: datetime | None = None`

**`BuildQueueRequest`** - Request body for queueing a new build run.

`definition_id: int`, `source_branch: str | None = None`, `source_version: str | None = None`, `parameters: dict[str, str] | None = None`

**`BuildRecordInfo`** - Type to store build task details.

`attempt: int`, `change_id: int | None`, `current_operation: str | None`, `details: TimelineReference | None`, `error_count: int | None = None`, `finish_time: datetime | None`, `id: UUID`, `identifier: str | None`, `issues: list[BuildIssue] | None = None`, `last_modified: datetime`, `log: BuildLogInfo | None`, `name: str`, `order: int | None = None`, `ref_name: str | None`, `parent_id: UUID | None`, `percent_complete: int | None`, `previous_attempts: list[BuildAttemptInfo]`, `queue_id: int | None = None`, `result: BuildRecordResult | None`, `result_code: str | None`, `start_time: datetime | None`, `state: BuildRecordState`, `task: BuildRecordTypeInfo | None`, `type_name: BuildRecordType`, `url: AnyUrl | None`, `warning_count: int | None = None`, `worker_name: str | None`

**`BuildRecordTypeInfo`** - Type to store build task type details.

`id: UUID`, `name: str`, `version: str`

**`BuildRetentionLease`** - A retention lease that protects a build from deletion.

`lease_id: int`, `owner_id: str`, `definition_id: int | None = None`, `run_id: int | None = None`, `days_valid: int | None = None`, `valid_until: datetime | None = None`, `created_on: datetime | None = None`, `protect_pipeline: bool | None = None`

**`BuildSearchCriteria`** - Search criteria for listing build runs.

`definition_id: int | None = None`, `status_filter: BuildStatus | None = None`, `branch_name: str | None = None`, `top: int | None = None`

**`PipelineDefinitionInfo`** - Type to store pipeline definition details.

`id: int`, `name: str`, `path: str`, `queue_status: PipelineQueueStatus`, `revision: int`, `url: Optional[Annotated[HttpUrl, UrlConstraints(max_length=2048, allowed_schemes=['https'], host_required=None, default_host=None, default_port=None, default_path=None, preserve_empty_path=None)]] = None`, `uri: str | None = None`, `type: PipelineDefinitionType | None = None`, `quality: PipelineDefinitionQuality | None = None`, `created_date: datetime | None = None`, `authored_by: _IdentityRef | None = None`, `project: ProjectInfo | None = None`, `queue: dict[str, object] | None = None`, `drafts: list[dict[str, object]] = <factory>`

**`TimelineReference`** - A reference to a sub-timeline within a build timeline record.

`change_id: int`, `id: UUID`, `url: AnyUrl`

### `pipelines/environment`

**`ApprovalCheckSettings`** - Settings for an Approval check on a pipeline environment.

`approvers: list[_EnvironmentIdentityRef] = <factory>`, `instructions: str = ''`, `requester_cannot_be_approver: bool = False`, `required_approver_count: int = 1`, `allow_approvers_to_approve_their_own_runs: bool = False`

**`CheckRunInfo`** - One check run of a check suite.

`id: str`, `status: str | None = None`, `result_message: str | None = None`

**`CheckSuiteInfo`** - The evaluation of the checks on one resource (a check suite).

`id: str`, `status: str | None = None`, `message: str | None = None`, `check_runs: list[CheckRunInfo] = <factory>`

**`CheckSuiteUpdateRequest`** - Body of `patch_check_suite`.

`action: CheckSuiteAction`, `check_id: str`

**`EnvironmentCheckInfo`** - A single check configuration on a pipeline environment.

`id: int`, `type: _CheckTypeRef`, `settings: ApprovalCheckSettings | None = None`, `settings_raw: dict[str, Any] | None = None`, `timeout: int | None = None`, `created_by: _EnvironmentIdentityRef | None = None`, `created_on: datetime | None = None`

**`EnvironmentDeploymentRecord`** - A single deployment record for a pipeline environment.

`id: int`, `definition_name: str = ''`, `definition: _DeploymentRecordDefinition | None = None`, `plan_id: str | None = None`, `stage_name: str | None = None`, `job_name: str | None = None`, `stage_attempt: int | None = None`, `job_attempt: int | None = None`, `queue_time: datetime | None = None`, `start_time: datetime | None = None`, `finish_time: datetime | None = None`, `result: str | None = None`, `owner: _DeploymentRecordOwner | None = None`

**`EnvironmentInfo`** - Minimal representation of an ADO pipeline environment.

`id: int`, `name: str`, `description: str = ''`, `created_by: _EnvironmentIdentityRef | None = None`, `created_on: datetime | None = None`, `last_modified_by: _EnvironmentIdentityRef | None = None`, `last_modified_on: datetime | None = None`, `project: _EnvironmentProjectRef | None = None`

**`EnvironmentRequest`** - Request body for creating a pipeline environment.

`name: str`, `description: str = ''`

### `pipelines/pipeline`

**`JobEventPayload`** - Payload for the job event (task completed) endpoint.

`name: JobEventName`, `task_id: UUID`, `job_id: UUID`, `result: JobEventResult`

**`JobFeedPayload`** - Payload for the job feed (append timeline record feed) endpoint.

`value: list[str]`, `count: int`

**`PipelineApproval`** - A pipeline environment approval request.

`id: str`, `status: PipelineApprovalStatus`, `steps: list[PipelineApprovalStep] = <factory>`, `instructions: str | None = None`, `blocked_approvers: list[_IdentityRef] = <factory>`, `min_required_approvers: int = 1`, `created_on: datetime | None = None`, `pipeline: _PipelineApprovalPipeline | None = None`

**`PipelineApprovalStep`** - A single step within a pipeline approval.

`assigned_approver: _IdentityRef`, `status: PipelineApprovalStatus`, `actual_approver: _IdentityRef | None = None`, `comment: str | None = None`

**`PipelineApprovalUpdateRequest`** - Request body item for patching a pipeline environment approval.

`approval_id: str`, `status: PipelineApprovalStatus`, `comment: str = ''`

**`PipelineInfo`** - A pipeline definition returned by the Pipelines REST API.

`id: int`, `revision: int`, `name: str`, `folder: str`, `url: AnyUrl`

**`PipelinePermissionEntry`** - Authorization state for a single pipeline or the all-pipelines wildcard.

`authorized: bool`, `authorized_by: _IdentityRef | None = None`, `authorized_on: datetime | None = None`, `id: int | None = None`

**`PipelinePreviewInfo`** - Response of a preview run: only the compiled YAML is returned.

`final_yaml: str`

**`PipelineRepositoryResource`** - Repository resource override of a pipeline run (the branch to run).

`ref_name: str`

**`PipelineResourcePermissions`** - Resource-level permissions response from the pipelinepermissions endpoint.

`resource: _PipelineResourceRef | None = None`, `all_pipelines: PipelinePermissionEntry | None = None`, `pipelines: list[PipelinePermissionEntry] = <factory>`

**`PipelineRunInfo`** - A pipeline run returned by the Pipelines REST API.

`id: int`, `name: str`, `state: PipelineRunState`, `result: PipelineRunResult | None = None`, `pipeline: PipelineInfo`, `created_date: datetime`, `finished_date: datetime | None = None`, `url: AnyUrl`, `template_parameters: dict[str, str] | None = None`, `variables: dict[str, VariableInfo] | None = None`, `final_yaml: str | None = None`

**`PipelineRunRepositories`** - Repository resources of a pipeline run, keyed by alias.

`self: PipelineRepositoryResource | None = None`

**`PipelineRunRequest`** - Request body for triggering a pipeline run.

`resources: PipelineRunResources | dict[str, Any] | None = None`, `preview_run: bool | None = None`, `variables: dict[str, VariableInfo] | None = None`, `template_parameters: dict[str, str] | None = None`, `stages_to_skip: list[str] | None = None`

**`PipelineRunResources`** - Typed resources of a pipeline run request.

`repositories: PipelineRunRepositories | None = None`

**`PlanTimelineInfo`** - One timeline of a plan.

`id: UUID`, `change_id: int | None = None`, `location: str | None = None`

**`TimelineRecordsUpdatePayload`** - Payload for the update timeline records endpoint.

`count: int`, `value: list[BuildRecordInfo]`

### `pipelines/release`

**`ReleaseArtifactMetadata`** - Artifact version to use when creating a release.

`alias: str`, `instance_reference: dict[str, Any]`

**`ReleaseDefinitionInfo`** - A release definition (classic release pipeline).

`id: int`, `name: str`, `path: str | None = None`, `revision: int | None = None`, `description: str | None = None`, `created_on: datetime | None = None`, `modified_on: datetime | None = None`, `created_by: _ReleaseIdentity | None = None`, `modified_by: _ReleaseIdentity | None = None`, `is_deleted: bool = False`, `is_disabled: bool = False`, `release_name_format: str | None = None`, `source: str | None = None`

**`ReleaseEnvironmentInfo`** - A release environment (one stage of a release).

`id: int`, `release_id: int | None = None`, `name: str = ''`, `status: str | None = None`, `rank: int | None = None`, `definition_environment_id: int | None = None`, `trigger_reason: str | None = None`, `created_on: datetime | None = None`, `modified_on: datetime | None = None`, `scheduled_deployment_time: datetime | None = None`, `time_to_deploy: float | None = None`

**`ReleaseEnvironmentUpdate`** - Request body to update the status of a release environment.

`status: ReleaseEnvironmentStatus`, `comment: str | None = None`, `scheduled_deployment_time: datetime | None = None`, `variables: dict[str, dict[str, Any]] | None = None`

**`ReleaseInfo`** - A release as returned by the Release API.

`id: int`, `name: str`, `status: str | None = None`, `description: str | None = None`, `reason: str | None = None`, `created_on: datetime | None = None`, `modified_on: datetime | None = None`, `created_by: _ReleaseIdentity | None = None`, `modified_by: _ReleaseIdentity | None = None`, `created_for: _ReleaseIdentity | None = None`, `release_definition: _ReleaseRef | None = None`, `release_definition_revision: int | None = None`, `release_name_format: str | None = None`, `keep_forever: bool = False`, `tags: list[str] = <factory>`, `environments: list[ReleaseEnvironmentInfo] = <factory>`

**`ReleaseStartRequest`** - Request body to create a release.

`definition_id: int`, `description: str | None = None`, `is_draft: bool = False`, `reason: str = 'manual'`, `manual_environments: list[str] | None = None`, `artifacts: list[ReleaseArtifactMetadata] = <factory>`, `variables: dict[str, dict[str, Any]] | None = None`

### `pipelines/secure_file`

**`SecureFileInfo`** - Minimal representation of an ADO secure file.

`id: UUID`, `name: str`, `created_on: datetime | None = None`, `modified_on: datetime | None = None`, `created_by: _IdentityRef | None = None`, `modified_by: _IdentityRef | None = None`

### `pipelines/task_group`

**`TaskGroupCreateRequest`** - Request body for creating a task group.

`name: str`, `tasks: list[dict[str, Any]]`, `description: str | None = None`, `category: str | None = None`, `comment: str | None = None`, `author: str | None = None`, `runs_on: list[str] = <factory>`

**`TaskGroupInfo`** - Minimal representation of an ADO task group.

`id: UUID`, `name: str`, `revision: int | None = None`, `description: str | None = None`, `category: str | None = None`, `comment: str | None = None`, `author: str | None = None`, `tasks: list[dict[str, Any]] = <factory>`

**`TaskGroupUpdateRequest`** - Request body for updating a task group.

`id: UUID`, `name: str`, `tasks: list[dict[str, Any]]`, `revision: int | None = None`, `description: str | None = None`, `category: str | None = None`, `comment: str | None = None`, `author: str | None = None`, `runs_on: list[str] = <factory>`

### `pipelines/variable_group`

**`VariableGroupCreateRequest`** - Request body for creating a variable group.

`name: str`, `variables: dict[str, VariableInfo]`, `variable_group_project_references: list[VariableGroupProjectReference]`, `description: str | None = None`, `type: str = 'Vsts'`, `provider_data: Any = None`

**`VariableGroupInfo`** - Type to store variable group details.

`created_by: VariableGroupUserInfo`, `created_on: datetime`, `description: str | None = None`, `id: int`, `is_shared: bool`, `modified_by: VariableGroupUserInfo`, `modified_on: datetime`, `name: str`, `type: str`, `variable_group_refs: list[VariableGroupProjectReference] | None = None`, `variables: dict[str, VariableInfo]`

**`VariableGroupProjectReference`** - A project reference entry within a variable group's project references list.

`description: str | None = None`, `name: str`, `project_reference: _VgProjectRef`

**`VariableGroupUpdateRequest`** - Request body for updating a variable group.

`name: str`, `variables: dict[str, VariableInfo]`, `variable_group_project_references: list[VariableGroupProjectReference] | None = None`, `description: str | None = None`, `type: str | None = None`, `provider_data: Any = None`

**`VariableGroupUserInfo`** - Type to store variable group user information.

`display_name: str | None = None`, `id: UUID`, `unique_name: str | None = None`

**`VariableInfo`** - Type to store information about variables.

`is_secret: bool = False`, `value: str | None = None`

### `repos/git`

**`AccessControlEntry`** - A single access control entry granting or denying permissions.

`descriptor: str`, `allow: int`, `deny: int`

**`AccessControlList`** - An access control list for a git security token.

`token: str`, `inherit_permissions: bool = True`, `entries: dict[str, AccessControlEntry] = <factory>`

**`AnnotatedTagInfo`** - An ADO annotated git tag (stored object in the object database).

`object_id: str = ''`, `name: str = ''`, `message: str = ''`, `tagged_object: _AnnotatedTagObject | None = None`, `tag_id: str | None = None`, `url: str | None = None`

**`AnnotatedTagRequest`** - Request body for creating an annotated tag via the ADO git API.

`name: str`, `message: str`, `tagged_object: _AnnotatedTagObject`

**`BranchStatistics`** - Ahead/behind commit counts for a branch relative to its base version.

`name: str`, `ahead_count: int`, `behind_count: int`, `commit: GitCommitRef | None = None`

**`CommitDiffPage`** - One page of results from the diffs/commits endpoint.

`changes: list[GitCommitChange] = <factory>`, `all_changes_included: bool = True`

**`GitCommitChange`** - A single change entry in a commit diff.

`change_type: list[GitChangeFlag]`, `item: GitCommitChangeItem`

**`GitCommitChangeItem`** - The item (file or folder) affected by a single commit change.

`path: str`, `is_folder: bool = False`

**`GitCommitRef`** - A minimal git commit reference.

`commit_id: str`, `comment: str | None = None`, `comment_truncated: bool = False`, `author: _GitUserDate | None = None`, `committer: _GitUserDate | None = None`, `parents: list[str] = <factory>`, `url: str | None = None`, `change_counts: dict[str, int] | None = None`, `statuses: list[GitStatus] = <factory>`, `work_items: list[WorkItemRef] = <factory>`

**`GitCommitSearchCriteria`** - Search criteria for listing commits in a repository.

`item_path: str | None = None`, `item_version: str | None = None`, `item_version_type: VersionDescriptorType | None = None`, `compare_version: str | None = None`, `compare_version_type: VersionDescriptorType | None = None`, `top: int | None = None`, `skip: int | None = None`

**`GitItem`** - A single file or folder entry returned by the items endpoint.

`object_id: str`, `git_object_type: GitObjectType`, `path: str`, `url: str | None = None`, `is_folder: bool = False`, `is_sym_link: bool = False`, `commit_id: str | None = None`

**`GitPushChange`** - A single file change within a push commit.

`change_type: GitChangeType`, `item: GitPushChangeItem`, `new_content: GitPushNewContent | None = None`, `source_server_item: str | None = None`

**`GitPushChangeItem`** - An item path within a push change.

`path: str`

**`GitPushCommit`** - A commit payload within a push request.

`comment: str`, `changes: list[GitPushChange]`

**`GitPushNewContent`** - New file content within a push change.

`content: str`, `content_type: GitPushContentType = 'rawtext'`

**`GitPushRefUpdate`** - A ref update entry within a push request.

`name: str`, `old_object_id: str`

**`GitPushRequest`** - Request body for `POST .../pushes`.

`ref_updates: list[GitPushRefUpdate]`, `commits: list[GitPushCommit]`

**`GitPushResult`** - The result of a successful push operation.

`push_id: int`, `commits: list[GitCommitRef]`

**`GitRef`** - A git ref (branch or tag) entry returned by the refs endpoint.

`name: str`, `object_id: str`, `creator: _IdentityRef | None = None`

**`GitRefFilter`** - Filter criteria for listing git refs.

`name_filter: str | None = None`, `name_contains: str | None = None`

**`GitRefUpdate`** - A ref update operation for creating, updating, or deleting a branch or tag.

`name: str`, `new_object_id: str`, `old_object_id: str`

**`GitStatus`** - A status entry attached to a git commit.

`id: int | None = None`, `state: GitStatusState`, `description: str | None = None`, `context: PullRequestStatusContext | None = None`, `creation_date: datetime | None = None`, `updated_date: datetime | None = None`, `target_url: str | None = None`

**`PullRequestStatusContext`** - The context identifier for a git or pull request status.

`name: str`, `genre: str | None = None`

**`RepositoryInfo`** - Type to store repository details.

`id: UUID`, `name: str`, `project: ProjectInfo`, `default_branch: str | None = None`, `size: int`, `remote_url: HttpUrl`, `ssh_url: str`, `web_url: HttpUrl`, `is_disabled: bool`, `is_in_maintenance: bool`, `is_fork: bool = False`, `url: Optional[Annotated[HttpUrl, UrlConstraints(max_length=2048, allowed_schemes=['https'], host_required=None, default_host=None, default_port=None, default_path=None, preserve_empty_path=None)]] = None`, `parent_repository: _GitRepositoryRef | None = None`

### `repos/policy`

**`PolicyConfigurationInfo`** - A single ADO branch policy configuration.

`id: int`, `type: PolicyType`, `is_enabled: bool`, `is_blocking: bool`, `settings: dict[str, Any]`, `is_deleted: bool = False`, `is_enterprise_managed: bool = False`, `revision: int | None = None`, `url: str | None = None`, `created_by: PolicyCreatedBy | None = None`, `created_date: str | None = None`

**`PolicyConfigurationRequest`** - Request body for creating or updating a policy configuration.

`is_enabled: bool`, `is_blocking: bool`, `type: PolicyTypeIdRef`, `settings: dict[str, Any]`

**`PolicyCreatedBy`** - Identity reference embedded in a policy configuration.

`id: UUID`, `display_name: str`

**`PolicyEvaluation`** - The result of evaluating one policy configuration against an artifact.

`evaluation_id: UUID`, `status: PolicyEvaluationStatus`, `configuration: PolicyEvaluationConfiguration`, `artifact_id: str | None = None`, `started_date: datetime | None = None`, `completed_date: datetime | None = None`, `context: dict[str, Any] | None = None`

**`PolicyEvaluationConfiguration`** - The policy configuration an evaluation was produced by.

`id: int`, `type: PolicyEvaluationType`, `is_enabled: bool = True`, `is_blocking: bool = False`, `settings: dict[str, Any] = <factory>`

**`PolicyEvaluationType`** - Policy type reference embedded in an evaluation's configuration.

`id: UUID`, `display_name: str | None = None`

**`PolicyScope`** - Repository or branch scope entry for a policy configuration.

`repository_id: UUID | None = None`, `ref_name: str | None = None`, `match_kind: PolicyScopeMatchKind | None = None`

**`PolicyType`** - Policy type, returned by the types API and embedded in configurations.

`id: UUID`, `display_name: str`, `url: str | None = None`, `description: str | None = None`

**`PolicyTypeIdRef`** - Minimal policy type reference used in write requests.

`id: UUID`

### `repos/policy_types`

**`BuildPolicySettings`** - Settings for the 'Build' policy.

`scope: list[PolicyScope]`, `build_definition_id: int`, `queue_on_source_update_only: bool`, `manual_queue_only: bool`, `valid_duration: float`, `display_name: str | None = None`, `filename_patterns: list[str] | None = None`

**`CommentRequirementsSettings`** - Settings for the 'Comment requirements' policy.

`scope: list[PolicyScope]`

**`CommitAuthorEmailSettings`** - Settings for the 'Commit author email validation' policy.

`scope: list[PolicyScope]`, `author_email_patterns: list[str] | None = None`

**`FileNameSettings`** - Settings for the 'File name restriction' policy.

`scope: list[PolicyScope]`, `filename_patterns: list[str] | None = None`

**`FileSizeRestrictionSettings`** - Settings for the 'File size restriction' policy.

`scope: list[PolicyScope]`, `maximum_git_blob_size_in_bytes: int`, `use_uncompressed_size: bool`

**`GitRepositorySettings`** - Settings for the 'Git repository settings' policy.

`scope: list[PolicyScope]`, `enforce_consistent_case: bool | None = None`, `reject_dot_git: bool | None = None`, `optimized_by_default: bool | None = None`, `breadcrumb_days: int | None = None`, `allowed_fork_targets: int | None = None`, `gvfs_only: bool | None = None`, `gvfs_exempt_users: Any | None = None`, `gvfs_allowed_version_ranges: Any | None = None`, `detect_rename_false_positives_by_default: bool | None = None`, `strict_vote_mode: bool | None = None`, `inherit_pull_request_creation_mode: bool | None = None`, `repo_pull_request_as_draft_by_default: bool | None = None`, `repo_pull_request_auto_complete_by_default: bool | None = None`

**`MergeStrategySettings`** - Settings for the 'Require a merge strategy' policy.

`scope: list[PolicyScope]`, `allow_no_fast_forward: bool | None = None`, `allow_squash: bool | None = None`, `allow_rebase: bool | None = None`, `allow_rebase_merge: bool | None = None`

**`MinimumReviewersSettings`** - Settings for the 'Minimum number of reviewers' policy.

`scope: list[PolicyScope]`, `minimum_approver_count: int`, `creator_vote_counts: bool`, `allow_downvotes: bool`, `reset_on_source_push: bool`, `require_vote_on_last_iteration: bool`, `reset_rejections_on_source_push: bool`, `block_last_pusher_vote: bool`, `require_vote_on_each_iteration: bool | None = None`

**`PathLengthSettings`** - Settings for the 'Path Length restriction' policy.

`scope: list[PolicyScope]`, `max_path_length: int`

**`RequiredReviewersSettings`** - Settings for the 'Required reviewers' policy.

`scope: list[PolicyScope]`, `required_reviewer_ids: list[UUID]`, `minimum_approver_count: int`, `creator_vote_counts: bool`, `message: str | None = None`, `filename_patterns: list[str] | None = None`

**`ReservedNamesSettings`** - Settings for the 'Reserved names restriction' policy.

`scope: list[PolicyScope]`

**`SearchBranchesPolicySettings`** - Settings for the 'GitRepositorySettingsPolicyName' policy.

`scope: list[PolicyScope]`, `search_branches: list[str]`

**`StatusPolicySettings`** - Settings for the 'Status' policy.

`scope: list[PolicyScope]`, `status_name: str`, `status_genre: StatusGenre`, `author_id: UUID`, `invalidate_on_source_update: bool`, `default_display_name: str`, `policy_applicability: Any | None = None`, `filename_patterns: list[str] | None = None`

**`WorkItemLinkingSettings`** - Settings for the 'Work item linking' policy.

`scope: list[PolicyScope]`

### `repos/pull_request`

**`CommitIdRef`** - Minimal commit reference for use in PR request bodies.

`commit_id: str`

**`GitAsyncOperationCommit`** - A commit to cherry-pick or revert.

`commit_id: str`

**`GitAsyncOperationDetail`** - Progress and outcome of an asynchronous git operation.

`conflict: bool | None = None`, `current_commit_id: str | None = None`, `failure_message: str | None = None`, `progress: float | None = None`, `status: str | None = None`, `timedout: bool | None = None`

**`GitAsyncOperationRequest`** - Body of a cherry-pick or revert request.

`generated_ref_name: str`, `onto_ref_name: str`, `source: GitAsyncOperationSource`

**`GitAsyncOperationSource`** - What a cherry-pick or revert applies: commits *or* a pull request.

`commit_list: list[GitAsyncOperationCommit] | None = None`, `pull_request_id: int | None = None`

**`GitCherryPickRequest`** - Request body for creating a git cherry-pick operation.

`generated_ref_name: str`, `onto_ref_name: str`, `source: GitAsyncOperationSource`

**`GitCherryPickResponse`** - A git cherry-pick operation.

`cherry_pick_id: int | None = None`, `status: GitAsyncOperationStatus`, `parameters: GitAsyncOperationRequest | None = None`, `detailed_status: GitAsyncOperationDetail | None = None`

**`GitForkRef`** - Source ref information for a PR created from a fork.

`name: str`, `object_id: str`, `repository: RepositoryRef`

**`GitMergeOperationStatusDetail`** - Status detail for a git merge operation.

`merge_commit_id: str | None = None`, `failure_message: str | None = None`

**`GitMergeRequest`** - Request body for creating a git merge operation.

`comment: str | None = None`, `parents: list[str]`

**`GitMergeResponse`** - Response from the git merge endpoint.

`merge_operation_id: int | None = None`, `status: GitMergeStatus`, `detailed_status: GitMergeOperationStatusDetail = <factory>`

**`GitRevertRequest`** - Request body for creating a git revert operation.

`generated_ref_name: str`, `onto_ref_name: str`, `source: GitAsyncOperationSource`

**`GitRevertResponse`** - A git revert operation.

`revert_id: int | None = None`, `status: GitAsyncOperationStatus`, `parameters: GitAsyncOperationRequest | None = None`, `detailed_status: GitAsyncOperationDetail | None = None`

**`IdentityIdRef`** - Minimal identity reference for use in PR request bodies (id only).

`id: str`

**`PullRequestCompletionOptions`** - Options applied when a pull request is completed.

`squash_merge: bool = True`, `delete_source_branch: bool = True`, `merge_strategy: PullRequestMergeStrategy | None = None`, `merge_commit_message: str | None = None`, `transition_work_items: bool = False`

**`PullRequestCreateRequest`** - Request body for creating a new pull request.

`title: str`, `source_ref_name: str`, `target_ref_name: str`, `completion_options: PullRequestCompletionOptions`, `description: str | None = None`, `work_item_refs: list[WorkItemRef] | None = None`

**`PullRequestIterationChange`** - A single file change entry from a PR iteration changes response.

`change_type: list[GitChangeFlag]`, `item: PullRequestIterationChangeItem`, `original_path: str | None = None`, `change_id: int | None = None`, `change_tracking_id: int | None = None`

**`PullRequestIterationChangeItem`** - A file-level item in a PR iteration change entry.

`path: str | None = None`, `is_folder: bool = False`, `object_id: str | None = None`, `original_object_id: str | None = None`, `url: AnyUrl | None = None`

**`PullRequestIterationContext`** - The pair of PR iterations being compared when a thread was created.

`first_comparing_iteration: int`, `second_comparing_iteration: int`

**`PullRequestIterationRecord`** - A single iteration (push) of a pull request.

`id: int`, `description: str | None = None`, `created_date: datetime | None = None`, `updated_date: datetime | None = None`, `source_ref_commit: GitCommitRef | None = None`, `target_ref_commit: GitCommitRef | None = None`, `common_ref_commit: GitCommitRef | None = None`, `has_more_commits: bool | None = None`, `reason: str | None = None`

**`PullRequestLabel`** - A label (tag) associated with a pull request.

`id: str | None = None`, `name: str`, `active: bool = True`, `url: str | None = None`

**`PullRequestListItem`** - A pull request entry as returned by the project-level PR list endpoint.

`pr_id: int`, `repository: RepositoryRef`, `title: str | None = None`, `description: str | None = None`, `source_ref_name: str | None = None`, `target_ref_name: str | None = None`, `created_by: _IdentityRef | None = None`, `creation_date: datetime | None = None`, `status: PullRequestStatus | None = None`, `is_draft: bool = False`, `merge_status: PullRequestMergeStatus | None = None`, `reviewers: list[PullRequestReviewer] = <factory>`, `labels: list[PullRequestLabel] = <factory>`, `closed_date: datetime | None = None`, `auto_complete_set_by: _IdentityRef | None = None`, `merge_failure_type: PullRequestMergeFailureType | None = None`, `merge_failure_message: str | None = None`, `has_multiple_merge_bases: bool = False`, `url: str | None = None`, `merge_id: str | None = None`, `last_merge_source_commit: GitCommitRef | None = None`, `last_merge_target_commit: GitCommitRef | None = None`, `last_merge_commit: GitCommitRef | None = None`, `supports_iterations: bool = False`

**`PullRequestProjectRef`** - Minimal project reference embedded in a pull request's repository.

`id: str`, `name: str | None = None`

**`PullRequestResponse`** - Full pull request resource, as returned by the ADO Git pull-requests API.

`pr_id: int`, `repository: RepositoryRef`, `status: PullRequestStatus`, `url: str`, `title: str`, `source_ref_name: str`, `target_ref_name: str`, `is_draft: bool = False`, `created_by: _IdentityRef | None = None`, `creation_date: datetime | None = None`, `closed_date: datetime | None = None`, `closed_by: _IdentityRef | None = None`, `reviewers: list[PullRequestReviewer] = <factory>`, `merge_status: PullRequestMergeStatus | None = None`, `merge_id: str | None = None`, `last_merge_source_commit: GitCommitRef | None = None`, `last_merge_target_commit: GitCommitRef | None = None`, `last_merge_commit: GitCommitRef | None = None`, `auto_complete_set_by: _IdentityRef | None = None`, `completion_options: PullRequestCompletionOptions | None = None`, `labels: list[PullRequestLabel] = <factory>`, `description: str | None = None`, `artifact_id: str | None = None`, `supports_iterations: bool = False`, `fork_source: GitForkRef | None = None`, `merge_failure_type: PullRequestMergeFailureType | None = None`, `merge_failure_message: str | None = None`, `has_multiple_merge_bases: bool = False`

**`PullRequestReviewer`** - A reviewer entry on a pull request.

`id: str`, `display_name: str`, `vote: PullRequestVote = 0`, `is_required: bool = False`, `has_declined: bool = False`, `is_flagged: bool = False`

**`PullRequestReviewerRequest`** - Request body for adding or updating a reviewer on a pull request.

`vote: PullRequestVote = 0`, `is_required: bool = False`, `is_reapprove: bool = False`

**`PullRequestReviewerVoteRequest`** - Request body for setting a reviewer's vote on a pull request.

`vote: PullRequestVote`, `is_reapprove: bool = False`

**`PullRequestSearchCriteria`** - Search criteria for listing pull requests.

`status: PullRequestStatus | None = None`, `creator_id: str | None = None`, `reviewer_id: str | None = None`, `source_ref_name: str | None = None`, `target_ref_name: str | None = None`, `repository_id: str | None = None`, `pull_request_id: int | None = None`, `source_version: str | None = None`, `min_time: datetime | None = None`, `max_time: datetime | None = None`

**`PullRequestStatusInfo`** - A status item as returned by the PR statuses GET endpoint.

`id: int | None = None`, `state: PullRequestStatusState`, `context: PullRequestStatusContext`, `description: str | None = None`, `target_url: AnyUrl | None = None`, `iteration_id: int | None = None`

**`PullRequestStatusRequest`** - Request body for posting a status item on a pull request.

`context: PullRequestStatusContext`, `description: str | None = None`, `iteration_id: int`, `state: PullRequestStatusState`, `target_url: AnyUrl | None = None`

**`PullRequestThreadCommentRequest`** - Type for storing a pull request comment.

`comment_type: PullRequestThreadCommentType`, `content: str`, `parent_comment_id: int`

**`PullRequestThreadCommentResponse`** - A single comment within a PR review thread.

`id: int | None = None`, `content: str | None = None`, `comment_type: PullRequestThreadCommentType | None = None`, `parent_comment_id: int`, `author: _IdentityRef | None = None`, `published_date: datetime | None = None`, `last_updated_date: datetime | None = None`, `last_content_updated_date: datetime | None = None`, `is_deleted: bool = False`

**`PullRequestThreadContext`** - File location context for a PR review thread.

`file_path: str`, `left_file_start: PullRequestThreadPosition | None = None`, `left_file_end: PullRequestThreadPosition | None = None`, `right_file_start: PullRequestThreadPosition | None = None`, `right_file_end: PullRequestThreadPosition | None = None`

**`PullRequestThreadHistoryContext`** - Extended PR-specific context for a review thread (iteration tracking).

`change_tracking_id: int | None = None`, `iteration_context: PullRequestIterationContext | None = None`

**`PullRequestThreadPosition`** - A position (line and offset) within a file in a PR thread context.

`line: int`, `offset: int`

**`PullRequestThreadRequest`** - Request body for creating a new review thread on a pull request.

`comments: list[PullRequestThreadCommentRequest]`, `status: PullRequestThreadStatus`, `thread_context: PullRequestThreadContext | None = None`

**`PullRequestThreadResponse`** - A review thread on a pull request.

`id: int | None = None`, `status: PullRequestThreadStatus | None = None`, `comments: list[PullRequestThreadCommentResponse] = <factory>`, `thread_context: PullRequestThreadContext | None = None`, `pull_request_thread_context: PullRequestThreadHistoryContext | None = None`, `published_date: datetime | None = None`, `last_updated_date: datetime | None = None`, `is_deleted: bool = False`, `properties: dict[str, Any] | None = None`

**`PullRequestUpdateRequest`** - Request body for patching a pull request.

`title: str | None = None`, `description: str | None = None`, `status: PullRequestStatus | None = None`, `is_draft: bool | None = None`, `completion_options: PullRequestCompletionOptions | None = None`, `last_merge_source_commit: CommitIdRef | None = None`, `work_item_refs: list[WorkItemRef] | None = None`, `auto_complete_set_by: IdentityIdRef | None = None`, `merge_status: PullRequestMergeStatus | None = None`

**`RepositoryRef`** - Minimal repository reference as returned in PR list responses.

`id: UUID`, `name: str | None = None`, `project: PullRequestProjectRef | None = None`

### `settings/hook`

**`HookPublisherInfo`** - Minimal representation of an ADO service-hooks publisher.

`id: str`, `name: str`, `description: str | None = None`

**`HookSubscriptionCreateRequest`** - Request body for creating a service-hooks subscription.

`publisher_id: str`, `event_type: str`, `resource_version: str`, `consumer_id: str`, `consumer_action_id: str`, `publisher_inputs: dict[str, Any] = <factory>`, `consumer_inputs: dict[str, Any] = <factory>`

**`HookSubscriptionInfo`** - Minimal representation of an ADO service-hooks subscription.

`id: UUID`, `status: HookSubscriptionStatus | None = None`, `publisher_id: str`, `event_type: str`, `consumer_id: str`, `consumer_action_id: str`, `resource_version: str | None = None`, `action_description: str | None = None`, `publisher_inputs: dict[str, Any] = <factory>`, `consumer_inputs: dict[str, Any] = <factory>`, `created_date: datetime | None = None`, `modified_date: datetime | None = None`

**`HookSubscriptionUpdateRequest`** - Request body for updating a service-hooks subscription.

`id: UUID`, `publisher_id: str`, `event_type: str`, `resource_version: str`, `consumer_id: str`, `consumer_action_id: str`, `publisher_inputs: dict[str, Any] = <factory>`, `consumer_inputs: dict[str, Any] = <factory>`

### `settings/notification`

**`NotificationAdminSettings`** - Administrator settings of a subscription.

`block_user_opt_out: bool | None = None`

**`NotificationChannel`** - Delivery channel (`EmailHtml`, `EmailPlaintext`, `User`, ...).

`type: str`, `address: str | None = None`, `use_custom_address: bool | None = None`

**`NotificationCriteria`** - Expression filter criteria.

`clauses: list[NotificationExpressionClause] = <factory>`, `groups: list[NotificationExpressionGroup] = <factory>`, `max_group_level: int = 0`

**`NotificationExpressionClause`** - One clause of an expression filter (`field operator value`).

`field_name: str`, `operator: str`, `value: str`, `logical_operator: str | None = None`, `index: int | None = None`

**`NotificationExpressionGroup`** - A parenthesised group of clauses (indexes into `clauses`).

`start: int`, `end: int`, `level: int | None = None`

**`NotificationFilter`** - Which events a subscription reacts to.

`type: str`, `event_type: str | None = None`, `criteria: NotificationCriteria | None = None`, `inclusions: list[str] | None = None`, `exclusions: list[str] | None = None`, `artifact_id: str | None = None`, `artifact_type: str | None = None`, `artifact_uri: str | None = None`

**`NotificationIdentity`** - Identity reference (subscriber, last modifier) of a subscription.

`id: str | None = None`, `display_name: str | None = None`, `unique_name: str | None = None`, `is_container: bool | None = None`

**`NotificationScope`** - Scope a subscription is tied to.

`type: str | None = None`, `id: str | None = None`, `name: str | None = None`

**`NotificationSubscription`** - A single ADO notification subscription.

`id: str`, `description: str = ''`, `filter: NotificationFilter | None = None`, `subscriber: NotificationIdentity | None = None`, `channel: NotificationChannel | None = None`, `scope: NotificationScope | None = None`, `status: str | None = None`, `url: str | None = None`, `flags: str | None = None`, `permissions: str | None = None`, `last_modified_by: NotificationIdentity | None = None`, `modified_date: datetime | None = None`, `admin_settings: NotificationAdminSettings | None = None`, `user_settings: NotificationUserSettings | None = None`, `diagnostics: dict[str, Any] | None = None`, `extended_properties: dict[str, str] | None = None`

**`NotificationSubscriptionCreate`** - Body of `post_notification_subscription`.

`description: str | None = None`, `filter: NotificationFilter`, `channel: NotificationChannel`, `subscriber: NotificationIdentity | None = None`, `scope: NotificationScope | None = None`

**`NotificationSubscriptionUpdate`** - Body of `patch_notification_subscription`; unassigned fields are not sent.

`description: str | None = None`, `filter: NotificationFilter | None = None`, `channel: NotificationChannel | None = None`, `scope: NotificationScope | None = None`, `status: str | None = None`, `admin_settings: NotificationAdminSettings | None = None`, `user_settings: NotificationUserSettings | None = None`

**`NotificationUserSettings`** - Per-user settings of a subscription.

`opted_out: bool | None = None`

### `settings/service_endpoint`

**`ServiceEndpointAuthorization`** - Authorization block for a service endpoint create or update request.

`scheme: str`, `parameters: dict[str, Any] = <factory>`

**`ServiceEndpointCreateRequest`** - Request body for creating a service endpoint.

`name: str`, `type: str`, `url: str`, `authorization: ServiceEndpointAuthorization`, `service_endpoint_project_references: list[ServiceEndpointProjectReference]`, `description: str | None = None`, `is_shared: bool = False`, `data: dict[str, Any] | None = None`

**`ServiceEndpointInfo`** - Minimal representation of an ADO service endpoint.

`id: UUID`, `name: str`, `type: str`, `url: str`, `is_shared: bool = False`, `is_ready: bool = False`, `owner: str | None = None`, `description: str | None = None`, `authorization_scheme: str | None = None`

**`ServiceEndpointProjectRef`** - Project id/name pair within a service endpoint project reference.

`id: str`, `name: str`

**`ServiceEndpointProjectReference`** - A project reference entry within a service endpoint's project references list.

`project_reference: ServiceEndpointProjectRef`, `name: str`, `description: str | None = None`

**`ServiceEndpointUpdateRequest`** - Request body for updating a service endpoint.

`id: UUID`, `name: str`, `type: str`, `url: str`, `authorization: ServiceEndpointAuthorization`, `service_endpoint_project_references: list[ServiceEndpointProjectReference]`, `description: str | None = None`, `is_shared: bool = False`, `data: dict[str, Any] | None = None`

### `test/test_results`

**`CodeCoverageData`** - Coverage of one flavor/platform combination as the API returns it.

`build_flavor: str = ''`, `build_platform: str = ''`, `coverage_stats: list[CodeCoverageStats] = <factory>`

**`CodeCoverageStats`** - One coverage figure (`Lines`, `Branches` ...).

`label: str`, `position: int`, `total: int`, `covered: int`, `is_delta_available: bool = False`

**`CodeCoverageSummary`** - What `get_code_coverage` returns for a build.

`coverage_data: list[CodeCoverageData] = <factory>`, `status: str | None = None`

**`FileCoverage`** - Line coverage of one source file (an entry of the `.cjson` blob).

`file_path: str`, `line_coverage_status: dict[str, str]`, `branch_coverage_status: dict[str, str] | None = None`

**`TestAttachmentInfo`** - An attachment of a test run or a test result.

`id: int`, `file_name: str`, `size: int | None = None`, `comment: str | None = None`, `url: str | None = None`

**`TestAttachmentRequest`** - Body of the attachment calls; `stream` is the base64 file content.

`stream: str`, `file_name: str`, `attachment_type: TestAttachmentType = 'GeneralAttachment'`, `comment: str | None = None`

**`TestCaseNameRef`** - Reference to a test case by name, as used in `TestResultCreate`.

`name: str`

**`TestIdentity`** - A user reference (owner, run-by). Shown as the **Owner** in the detail pane.

`id: str`, `display_name: str | None = None`

**`TestResultCreate`** - One result of `post_test_results`.

`test_case_title: str`, `automated_test_name: str`, `test_case: TestCaseNameRef`, `outcome: TestOutcome`, `state: str = 'Completed'`, `started_date: datetime | None = None`, `completed_date: datetime | None = None`, `priority: int | None = None`, `automated_test_storage: str | None = None`, `computer_name: str | None = None`, `comment: str | None = None`, `error_message: str | None = None`, `stack_trace: str | None = None`, `failure_type: str | None = None`, `owner: TestIdentity | None = None`, `run_by: TestIdentity | None = None`

**`TestResultInfo`** - A test result as the Tests tab shows it.

`id: int`, `outcome: str | None = None`, `state: str | None = None`, `test_case_title: str | None = None`, `automated_test_name: str | None = None`, `automated_test_storage: str | None = None`, `test_case: _Named | None = None`, `comment: str | None = None`, `error_message: str | None = None`, `stack_trace: str | None = None`, `failure_type: str | None = None`, `computer_name: str | None = None`, `priority: int | None = None`, `duration_in_ms: float | None = None`, `started_date: datetime | None = None`, `completed_date: datetime | None = None`, `owner: _UserRef | None = None`, `run_by: _UserRef | None = None`, `last_updated_by: _UserRef | None = None`

**`TestResultRef`** - The id the server assigned to a posted result.

`id: int`, `automated_test_name: str | None = None`, `outcome: str | None = None`

**`TestResultUpdate`** - One partial update of `patch_test_results`.

`id: int`, `outcome: TestOutcome | None = None`, `comment: str | None = None`, `associated_bugs: list[_BugRef] | None = None`

**`TestRunCreate`** - Body of `post_test_run`.

`name: str`, `build: _BuildRef`, `is_automated: bool = True`, `state: Literal[<TestRunState.NOT_STARTED: 'NotStarted'>, <TestRunState.IN_PROGRESS: 'InProgress'>] = 'InProgress'`, `started_date: datetime | None = None`, `comment: str | None = None`, `owner: TestIdentity | None = None`

**`TestRunInfo`** - A test run as returned by the API.

`id: int`, `name: str`, `state: TestRunState | None = None`, `total_tests: int | None = None`, `passed_tests: int | None = None`, `unanalyzed_tests: int | None = None`

**`TestRunUpdate`** - Body of `patch_test_run` (partial update).

`state: TestRunState | None = None`, `comment: str | None = None`, `completed_date: datetime | None = None`

---

## Enums

80 enums.  The value after `=` is what ADO sends and expects.

| Enum | Members |
|---|---|
| `BoardColumnType` | `INCOMING` = `incoming`, `IN_PROGRESS` = `inProgress`, `OUTGOING` = `outgoing` |
| `BugsBehavior` | `OFF` = `off`, `AS_REQUIREMENTS` = `asRequirements`, `AS_TASKS` = `asTasks` |
| `BuildExpand` | `NONE` = `none`, `TRIGGERS` = `triggers`, `VARIABLES` = `variables`, `TAGS` = `tags`, `PROJECT` = `project`, `RETENTION_RULES` = `retentionRules`, `ALL` = `all` |
| `BuildIssueType` | `ERROR` = `error`, `WARNING` = `warning` |
| `BuildLogType` | `CONTAINER` = `Container` |
| `BuildPriority` | `ABOVE_NORMAL` = `aboveNormal`, `BELOW_NORMAL` = `belowNormal`, `HIGH` = `high`, `LOW` = `low`, `NORMAL` = `normal` |
| `BuildReason` | `ALL` = `all`, `BATCHED_CI` = `batchedCI`, `BUILD_COMPLETION` = `buildCompletion`, `CHECK_IN_SHELVESET` = `checkInShelveset`, `EXTERNAL_EVENT` = `externalEvent`, `INDIVIDUAL_CI` = `individualCI`, `MANUAL` = `manual`, `NONE` = `none`, `PULL_REQUEST` = `pullRequest`, `RESOURCE_TRIGGER` = `resourceTrigger`, `SCHEDULE` = `schedule`, `SCHEDULE_FORCED` = `scheduleForced`, `TRIGGERED` = `triggered`, `USER_CREATED` = `userCreated`, `VALIDATE_SHELVESET` = `validateShelveset` |
| `BuildRecordResult` | `ABANDONED` = `abandoned`, `CANCELED` = `canceled`, `FAILED` = `failed`, `SKIPPED` = `skipped`, `SUCCEEDED` = `succeeded`, `SUCCEEDED_WITH_ISSUES` = `succeededWithIssues` |
| `BuildRecordState` | `COMPLETED` = `completed`, `IN_PROGRESS` = `inProgress`, `PENDING` = `pending` |
| `BuildRecordType` | `CHECKPOINT` = `Checkpoint`, `CHECKPOINT_APPROVAL` = `Checkpoint.Approval`, `CHECKPOINT_AUTHORIZATION` = `Checkpoint.Authorization`, `CHECKPOINT_EXTENDS_CHECK` = `Checkpoint.ExtendsCheck`, `CHECKPOINT_TASK_CHECK` = `Checkpoint.TaskCheck`, `PHASE` = `Phase`, `STAGE` = `Stage`, `JOB` = `Job`, `TASK` = `Task`, `OTHER` = `Other` |
| `BuildResult` | `CANCELED` = `canceled`, `FAILED` = `failed`, `NONE` = `none`, `PARTIALLY_SUCCEEDED` = `partiallySucceeded`, `SUCCEEDED` = `succeeded` |
| `BuildStageState` | `RETRY` = `retry`, `CANCEL` = `cancel` |
| `BuildStatus` | `ALL` = `all`, `CANCELLING` = `cancelling`, `COMPLETED` = `completed`, `IN_PROGRESS` = `inProgress`, `NONE` = `none`, `NOT_STARTED` = `notStarted`, `POSTPONED` = `postponed` |
| `CheckSuiteAction` | `RERUN` = `0`, `BYPASS` = `1`, `DEFER` = `2` |
| `ClassificationNodeType` | `ITERATION` = `iteration`, `AREA` = `area` |
| `ClassificationNodeUrlType` | `ITERATIONS` = `iterations`, `AREAS` = `areas` |
| `GitAsyncOperationStatus` | `ABANDONED` = `abandoned`, `COMPLETED` = `completed`, `FAILED` = `failed`, `IN_PROGRESS` = `inProgress`, `NOT_SET` = `notSet`, `QUEUED` = `queued` |
| `GitChangeFlag` | `NONE` = `none`, `ADD` = `add`, `EDIT` = `edit`, `ENCODING` = `encoding`, `RENAME` = `rename`, `DELETE` = `delete`, `UNDELETE` = `undelete`, `BRANCH` = `branch`, `MERGE` = `merge`, `LOCK` = `lock`, `ROLLBACK` = `rollback`, `SOURCE_RENAME` = `sourceRename`, `TARGET_RENAME` = `targetRename`, `PROPERTY` = `property`, `ALL` = `all` |
| `GitChangeType` | `ADD` = `add`, `EDIT` = `edit`, `DELETE` = `delete`, `RENAME` = `rename` |
| `GitCherryPickStatus` | `ABANDONED` = `abandoned`, `COMPLETED` = `completed`, `FAILED` = `failed`, `IN_PROGRESS` = `inProgress`, `NOT_SET` = `notSet`, `QUEUED` = `queued` |
| `GitMergeStatus` | `QUEUED` = `queued`, `IN_PROGRESS` = `inProgress`, `COMPLETED` = `completed`, `FAILED` = `failed`, `ABANDONED` = `abandoned` |
| `GitObjectType` | `BLOB` = `blob`, `COMMIT` = `commit`, `TAG` = `tag`, `TREE` = `tree` |
| `GitPushContentType` | `RAWTEXT` = `rawtext`, `BASE64ENCODED` = `base64encoded` |
| `GitRevertStatus` | `ABANDONED` = `abandoned`, `COMPLETED` = `completed`, `FAILED` = `failed`, `IN_PROGRESS` = `inProgress`, `NOT_SET` = `notSet`, `QUEUED` = `queued` |
| `GitStatusState` | `NOT_SET` = `notSet`, `PENDING` = `pending`, `SUCCEEDED` = `succeeded`, `FAILED` = `failed`, `ERROR` = `error`, `NOT_APPLICABLE` = `notApplicable` |
| `GraphSubjectKind` | `USER` = `User`, `GROUP` = `Group` |
| `HookSubscriptionStatus` | `DISABLED_BY_INACTIVITY` = `disabledByInactivity`, `DISABLED_BY_SYSTEM` = `disabledBySystem`, `DISABLED_BY_USER` = `disabledByUser`, `ENABLED` = `enabled`, `ON_PROBATION` = `onProbation` |
| `IdentityMembership` | `NONE` = `None`, `DIRECT` = `Direct`, `EXPANDED` = `Expanded`, `EXPANDED_UP` = `ExpandedUp`, `EXPANDED_DOWN` = `ExpandedDown` |
| `JobEventName` | `TASK_COMPLETED` = `TaskCompleted` |
| `JobEventResult` | `SUCCEEDED` = `succeeded`, `FAILED` = `failed`, `SKIPPED` = `skipped` |
| `JobRequestResult` | `SUCCEEDED` = `succeeded`, `SUCCEEDED_WITH_ISSUES` = `succeededWithIssues`, `FAILED` = `failed`, `CANCELED` = `canceled`, `ABANDONED` = `abandoned` |
| `PipelineApprovalExpand` | `NONE` = `none`, `STEPS` = `steps`, `PERMISSIONS` = `permissions` |
| `PipelineApprovalStatus` | `APPROVED` = `approved`, `CANCELED` = `canceled`, `FAILED` = `failed`, `PENDING` = `pending`, `REJECTED` = `rejected`, `SKIPPED` = `skipped`, `TIMED_OUT` = `timedOut`, `UNDEFINED` = `undefined` |
| `PipelineDefinitionQuality` | `DEFINITION` = `definition`, `DRAFT` = `draft` |
| `PipelineDefinitionType` | `BUILD` = `build`, `XAML` = `xaml` |
| `PipelineQueueStatus` | `DISABLED` = `disabled`, `ENABLED` = `enabled`, `PAUSED` = `paused` |
| `PipelineResourceType` | `ENDPOINT` = `endpoint`, `ENVIRONMENT` = `environment`, `QUEUE` = `queue`, `REPOSITORY` = `repository`, `SECURE_FILE` = `securefile`, `VARIABLE_GROUP` = `variablegroup` |
| `PipelineRunResult` | `UNKNOWN` = `unknown`, `SUCCEEDED` = `succeeded`, `FAILED` = `failed`, `CANCELED` = `canceled` |
| `PipelineRunState` | `UNKNOWN` = `unknown`, `IN_PROGRESS` = `inProgress`, `CANCELING` = `canceling`, `COMPLETED` = `completed` |
| `PolicyEvaluationStatus` | `QUEUED` = `queued`, `RUNNING` = `running`, `APPROVED` = `approved`, `REJECTED` = `rejected`, `NOT_APPLICABLE` = `notApplicable`, `BROKEN` = `broken` |
| `PolicyScopeMatchKind` | `EXACT` = `Exact`, `PREFIX` = `Prefix`, `DEFAULT_BRANCH` = `DefaultBranch` |
| `ProcessType` | `SYSTEM` = `system`, `INHERITED` = `inherited` |
| `ProjectState` | `ALL` = `all`, `CREATE_PENDING` = `createPending`, `DELETED` = `deleted`, `DELETING` = `deleting`, `NEW` = `new`, `UNCHANGED` = `unchanged`, `WELL_FORMED` = `wellFormed` |
| `ProjectVisibility` | `PRIVATE` = `private`, `PUBLIC` = `public`, `UNCHANGED` = `unchanged` |
| `PullRequestMergeFailureType` | `NONE` = `none`, `UNKNOWN` = `unknown`, `CASE_SENSITIVE` = `caseSensitive`, `OBJECT_TOO_LARGE` = `objectTooLarge` |
| `PullRequestMergeStatus` | `NOT_SET` = `notSet`, `QUEUED` = `queued`, `CONFLICTS` = `conflicts`, `SUCCEEDED` = `succeeded`, `REJECTED_BY_POLICY` = `rejectedByPolicy`, `FAILURE` = `failure` |
| `PullRequestMergeStrategy` | `NO_FAST_FORWARD` = `noFastForward`, `SQUASH` = `squash`, `REBASE` = `rebase`, `REBASE_MERGE` = `rebaseMerge` |
| `PullRequestStatus` | `ACTIVE` = `active`, `ABANDONED` = `abandoned`, `COMPLETED` = `completed` |
| `PullRequestStatusState` | `ERROR` = `error`, `FAILED` = `failed`, `NOT_APPLICABLE` = `notApplicable`, `NOT_SET` = `notSet`, `PENDING` = `pending`, `SUCCEEDED` = `succeeded` |
| `PullRequestThreadCommentType` | `UNKNOWN` = `unknown`, `TEXT` = `text`, `CODE_CHANGE` = `codeChange`, `SYSTEM` = `system` |
| `PullRequestThreadStatus` | `ACTIVE` = `active`, `BY_DESIGN` = `byDesign`, `CLOSED` = `closed`, `FIXED` = `fixed`, `PENDING` = `pending`, `UNKNOWN` = `unknown`, `WONT_FIX` = `wontFix` |
| `PullRequestVote` | `APPROVED` = `10`, `APPROVED_WITH_SUGGESTIONS` = `5`, `NO_VOTE` = `0`, `WAITING_FOR_AUTHOR` = `-5`, `REJECTED` = `-10` |
| `RecursionLevel` | `NONE` = `none`, `ONE_LEVEL` = `oneLevel`, `FULL` = `full` |
| `ReleaseDefinitionExpands` | `NONE` = `none`, `ENVIRONMENTS` = `environments`, `ARTIFACTS` = `artifacts`, `TRIGGERS` = `triggers`, `VARIABLES` = `variables`, `TAGS` = `tags`, `LAST_RELEASE` = `lastRelease` |
| `ReleaseDefinitionQueryOrder` | `ID_ASCENDING` = `idAscending`, `ID_DESCENDING` = `idDescending`, `NAME_ASCENDING` = `nameAscending`, `NAME_DESCENDING` = `nameDescending` |
| `ReleaseEnvironmentStatus` | `UNDEFINED` = `undefined`, `NOT_STARTED` = `notStarted`, `IN_PROGRESS` = `inProgress`, `SUCCEEDED` = `succeeded`, `CANCELED` = `canceled`, `REJECTED` = `rejected`, `QUEUED` = `queued`, `SCHEDULED` = `scheduled`, `PARTIALLY_SUCCEEDED` = `partiallySucceeded` |
| `ReleaseExpands` | `NONE` = `none`, `ENVIRONMENTS` = `environments`, `ARTIFACTS` = `artifacts`, `APPROVALS` = `approvals`, `MANUAL_INTERVENTIONS` = `manualInterventions`, `VARIABLES` = `variables`, `TAGS` = `tags` |
| `ReleaseQueryOrder` | `DESCENDING` = `descending`, `ASCENDING` = `ascending` |
| `ReleaseStatus` | `UNDEFINED` = `undefined`, `DRAFT` = `draft`, `ACTIVE` = `active`, `ABANDONED` = `abandoned` |
| `SprintIterationTimeframe` | `PAST` = `past`, `CURRENT` = `current`, `FUTURE` = `future` |
| `StatusGenre` | `BUILD` = `build`, `CHECKS` = `checks`, `MERGE` = `merge`, `TEST` = `test` |
| `TestAttachmentType` | `GENERAL` = `GeneralAttachment`, `CONSOLE_LOG` = `ConsoleLog` |
| `TestOutcome` | `PASSED` = `Passed`, `FAILED` = `Failed`, `NOT_EXECUTED` = `NotExecuted`, `INCONCLUSIVE` = `Inconclusive`, `BLOCKED` = `Blocked`, `TIMEOUT` = `Timeout`, `ERROR` = `Error`, `ABORTED` = `Aborted`, `NOT_APPLICABLE` = `NotApplicable`, `WARNING` = `Warning`, `PAUSED` = `Paused` |
| `TestRunState` | `NOT_STARTED` = `NotStarted`, `IN_PROGRESS` = `InProgress`, `COMPLETED` = `Completed`, `ABORTED` = `Aborted`, `DELETED` = `255`, `OTHER` = `Other` |
| `TestSuiteType` | `STATIC` = `staticTestSuite`, `DYNAMIC` = `dynamicTestSuite`, `REQUIREMENT` = `requirementTestSuite` |
| `TextFormat` | `HTML` = `html`, `MARKDOWN` = `markdown` |
| `Unset` | `UNSET` = `unset` |
| `VersionDescriptorType` | `BRANCH` = `branch`, `TAG` = `tag`, `COMMIT` = `commit`, `TIP` = `tip` |
| `WikiType` | `PROJECT_WIKI` = `projectWiki`, `CODE_WIKI` = `codeWiki` |
| `WorkItemArtifactUrlPrefix` | `BUILD` = `vstfs:///Build/Build`, `COMMIT` = `vstfs:///Git/Commit`, `PULL_REQUEST` = `vstfs:///Git/PullRequestId` |
| `WorkItemExpand` | `NONE` = `none`, `RELATIONS` = `relations`, `FIELDS` = `fields`, `LINKS` = `links`, `ALL` = `all` |
| `WorkItemFieldName` | `ID` = `System.Id`, `TITLE` = `System.Title`, `DESCRIPTION` = `System.Description`, `WORK_ITEM_TYPE` = `System.WorkItemType`, `STATE` = `System.State`, `REASON` = `System.Reason`, `ASSIGNED_TO` = `System.AssignedTo`, `CREATED_DATE` = `System.CreatedDate`, `CREATED_BY` = `System.CreatedBy`, `CHANGED_DATE` = `System.ChangedDate`, `CHANGED_BY` = `System.ChangedBy`, `COMMENT_COUNT` = `System.CommentCount`, `TEAM_PROJECT` = `System.TeamProject`, `AREA_PATH` = `System.AreaPath`, `AREA_ID` = `System.AreaId`, `ITERATION_PATH` = `System.IterationPath`, `ITERATION_ID` = `System.IterationId`, `NODE_NAME` = `System.NodeName`, `REV` = `System.Rev`, `HISTORY` = `System.History`, `ATTACHED_FILE_COUNT` = `System.AttachedFileCount`, `HYPERLINK_COUNT` = `System.HyperLinkCount`, `EXTERNAL_LINK_COUNT` = `System.ExternalLinkCount`, `RELATED_LINK_COUNT` = `System.RelatedLinkCount`, `REMOTE_LINK_COUNT` = `System.RemoteLinkCount`, `TAGS` = `System.Tags`, `BOARD_COLUMN` = `System.BoardColumn`, `BOARD_COLUMN_DONE` = `System.BoardColumnDone`, `BOARD_LANE` = `System.BoardLane`, `PARENT` = `System.Parent`, `IS_DELETED` = `System.IsDeleted`, `PRIORITY` = `Microsoft.VSTS.Common.Priority`, `SEVERITY` = `Microsoft.VSTS.Common.Severity`, `VALUE_AREA` = `Microsoft.VSTS.Common.ValueArea`, `BUSINESS_VALUE` = `Microsoft.VSTS.Common.BusinessValue`, `TIME_CRITICALITY` = `Microsoft.VSTS.Common.TimeCriticality`, `RISK` = `Microsoft.VSTS.Common.Risk`, `ACTIVITY` = `Microsoft.VSTS.Common.Activity`, `DISCIPLINE` = `Microsoft.VSTS.Common.Discipline`, `STACK_RANK` = `Microsoft.VSTS.Common.StackRank`, `BACKLOG_PRIORITY` = `Microsoft.VSTS.Common.BacklogPriority`, `CLOSED_DATE` = `Microsoft.VSTS.Common.ClosedDate`, `CLOSED_BY` = `Microsoft.VSTS.Common.ClosedBy`, `ACTIVATED_BY` = `Microsoft.VSTS.Common.ActivatedBy`, `ACTIVATED_DATE` = `Microsoft.VSTS.Common.ActivatedDate`, `RESOLVED_DATE` = `Microsoft.VSTS.Common.ResolvedDate`, `RESOLVED_BY` = `Microsoft.VSTS.Common.ResolvedBy`, `RESOLVED_REASON` = `Microsoft.VSTS.Common.ResolvedReason`, `ACCEPTANCE_CRITERIA` = `Microsoft.VSTS.Common.AcceptanceCriteria`, `STATE_CHANGE_DATE` = `Microsoft.VSTS.Common.StateChangeDate`, `TRIAGE` = `Microsoft.VSTS.Common.Triage`, `RESOLUTION` = `Microsoft.VSTS.Common.Resolution`, `RATING` = `Microsoft.VSTS.Common.Rating`, `CLOSED_STATUS` = `Microsoft.VSTS.Common.ClosedStatus`, `REMAINING_WORK` = `Microsoft.VSTS.Scheduling.RemainingWork`, `COMPLETED_WORK` = `Microsoft.VSTS.Scheduling.CompletedWork`, `ORIGINAL_ESTIMATE` = `Microsoft.VSTS.Scheduling.OriginalEstimate`, `EFFORT` = `Microsoft.VSTS.Scheduling.Effort`, `STORY_POINTS` = `Microsoft.VSTS.Scheduling.StoryPoints`, `SIZE` = `Microsoft.VSTS.Scheduling.Size`, `START_DATE` = `Microsoft.VSTS.Scheduling.StartDate`, `FINISH_DATE` = `Microsoft.VSTS.Scheduling.FinishDate`, `TARGET_DATE` = `Microsoft.VSTS.Scheduling.TargetDate`, `INTEGRATION_BUILD` = `Microsoft.VSTS.Build.IntegrationBuild`, `FOUND_IN` = `Microsoft.VSTS.Build.FoundIn`, `CODE_REVIEW_CONTEXT` = `Microsoft.VSTS.CodeReview.Context`, `CODE_REVIEW_CONTEXT_OWNER` = `Microsoft.VSTS.CodeReview.ContextOwner`, `CODE_REVIEW_CONTEXT_TYPE` = `Microsoft.VSTS.CodeReview.ContextType`, `CODE_REVIEW_REBASED_SHA` = `Microsoft.VSTS.CodeReview.RebasedSha`, `FEEDBACK_APPLICATION_ID` = `Microsoft.VSTS.Feedback.ApplicationId`, `FEEDBACK_APPLICATION_LAUNCH_INSTRUCTIONS` = `Microsoft.VSTS.Feedback.ApplicationLaunchInstructions`, `FEEDBACK_APPLICATION_START_INFORMATION` = `Microsoft.VSTS.Feedback.ApplicationStartInformation`, `FEEDBACK_APPLICATION_TYPE` = `Microsoft.VSTS.Feedback.ApplicationType`, `FEEDBACK_RATING` = `Microsoft.VSTS.Feedback.Rating`, `FEEDBACK_USER_TEXT` = `Microsoft.VSTS.Feedback.UserText`, `REPRO_STEPS` = `Microsoft.VSTS.TCM.ReproSteps`, `SYSTEM_INFO` = `Microsoft.VSTS.TCM.SystemInfo`, `AUTOMATION_STATUS` = `Microsoft.VSTS.TCM.AutomationStatus`, `AUTOMATED_TEST_ID` = `Microsoft.VSTS.TCM.AutomatedTestId`, `AUTOMATED_TEST_NAME` = `Microsoft.VSTS.TCM.AutomatedTestName`, `AUTOMATED_TEST_STORAGE` = `Microsoft.VSTS.TCM.AutomatedTestStorage`, `AUTOMATED_TEST_TYPE` = `Microsoft.VSTS.TCM.AutomatedTestType`, `TCM_ISSUE_URL` = `Microsoft.VSTS.TCM.IssueUrl`, `LOCAL_DATA_SOURCE` = `Microsoft.VSTS.TCM.LocalDataSource`, `TEST_PARAMETERS` = `Microsoft.VSTS.TCM.Parameters`, `TEST_STEPS` = `Microsoft.VSTS.TCM.Steps`, `TEST_SUITE_AUDIT` = `Microsoft.VSTS.TCM.TestSuiteAudit`, `TEST_SUITE_TYPE` = `Microsoft.VSTS.TCM.TestSuiteType`, `TEST_SUITE_TYPE_ID` = `Microsoft.VSTS.TCM.TestSuiteTypeId`, `BLOCKED` = `Microsoft.VSTS.CMMI.Blocked`, `COMMITTED` = `Microsoft.VSTS.CMMI.Committed`, `ESCALATE` = `Microsoft.VSTS.CMMI.Escalate`, `CMMI_ACTION_PATH` = `Microsoft.VSTS.CMMI.ActionPath`, `CMMI_APPROVED` = `Microsoft.VSTS.CMMI.Approved`, `CMMI_CALLED_BY` = `Microsoft.VSTS.CMMI.CalledBy`, `CMMI_CALLED_DATE` = `Microsoft.VSTS.CMMI.CalledDate`, `CMMI_CHANGE_REQUEST_VALIDATED` = `Microsoft.VSTS.CMMI.ChangeRequestValidated`, `CMMI_FOUND_IN_ENVIRONMENT` = `Microsoft.VSTS.CMMI.FoundInEnvironment`, `CMMI_HOW_FOUND_CATEGORY` = `Microsoft.VSTS.CMMI.HowFoundCategory`, `CMMI_IMPACT` = `Microsoft.VSTS.CMMI.Impact`, `CMMI_IMPACT_ON_ARCHITECTURE` = `Microsoft.VSTS.CMMI.ImpactOnArchitecture`, `CMMI_IMPACT_ON_DEVELOPMENT` = `Microsoft.VSTS.CMMI.ImpactOnDevelopment`, `CMMI_IMPACT_ON_TECHNICAL_PUBLICATIONS` = `Microsoft.VSTS.CMMI.ImpactOnTechnicalPublications`, `CMMI_IMPACT_ON_TEST` = `Microsoft.VSTS.CMMI.ImpactOnTest`, `CMMI_IMPACT_ON_USER_EXPERIENCE` = `Microsoft.VSTS.CMMI.ImpactOnUserExperience`, `CMMI_ISSUE` = `Microsoft.VSTS.CMMI.Issue`, `CMMI_MINUTES` = `Microsoft.VSTS.CMMI.Minutes`, `CMMI_MITIGATION_PLAN` = `Microsoft.VSTS.CMMI.MitigationPlan`, `CMMI_MITIGATION_TRIGGERS` = `Microsoft.VSTS.CMMI.MitigationTriggers`, `CMMI_PROBABILITY` = `Microsoft.VSTS.CMMI.Probability`, `CMMI_PROPOSED_FIX` = `Microsoft.VSTS.CMMI.ProposedFix`, `CMMI_PURPOSE` = `Microsoft.VSTS.CMMI.Purpose`, `CMMI_ROOT_CAUSE` = `Microsoft.VSTS.CMMI.RootCause`, `CMMI_SUBJECT_MATTER_EXPERT1` = `Microsoft.VSTS.CMMI.SubjectMatterExpert1`, `CMMI_SUBJECT_MATTER_EXPERT2` = `Microsoft.VSTS.CMMI.SubjectMatterExpert2`, `CMMI_SUBJECT_MATTER_EXPERT3` = `Microsoft.VSTS.CMMI.SubjectMatterExpert3`, `CMMI_TARGET_RESOLVE_DATE` = `Microsoft.VSTS.CMMI.TargetResolveDate`, `CMMI_TASK_TYPE` = `Microsoft.VSTS.CMMI.TaskType`, `CMMI_USER_ACCEPTANCE_TEST` = `Microsoft.VSTS.CMMI.UserAcceptanceTest` |
| `WorkItemFieldType` | `BOOLEAN` = `boolean`, `DATE_TIME` = `dateTime`, `DOUBLE` = `double`, `GUID` = `guid`, `HTML` = `html`, `HISTORY` = `history`, `IDENTITY` = `identity`, `INTEGER` = `integer`, `PLAIN_TEXT` = `plainText`, `PICK_LIST_DOUBLE` = `picklistDouble`, `PICK_LIST_INTEGER` = `picklistInteger`, `PICK_LIST_STRING` = `picklistString`, `STRING` = `string`, `TREE_PATH` = `treePath` |
| `WorkItemQueryExpand` | `NONE` = `none`, `MINIMAL` = `minimal`, `CLAUSES` = `clauses`, `ALL` = `all` |
| `WorkItemQueryType` | `FLAT` = `flat`, `ONE_HOP` = `oneHop`, `TREE` = `tree` |
| `WorkItemRelationType` | `ARTIFACT_LINK` = `ArtifactLink`, `ATTACHED_FILE` = `AttachedFile`, `HYPERLINK` = `Hyperlink`, `RELATED` = `System.LinkTypes.Related`, `DUPLICATE` = `System.LinkTypes.Duplicate-Forward`, `DUPLICATE_OF` = `System.LinkTypes.Duplicate-Reverse`, `SUCCESSOR` = `System.LinkTypes.Dependency-Forward`, `PREDECESSOR` = `System.LinkTypes.Dependency-Reverse`, `CHILD` = `System.LinkTypes.Hierarchy-Forward`, `PARENT` = `System.LinkTypes.Hierarchy-Reverse`, `TESTED_BY` = `Microsoft.VSTS.Common.TestedBy-Forward`, `TESTS` = `Microsoft.VSTS.Common.TestedBy-Reverse`, `TEST_CASE` = `Microsoft.VSTS.TestCase.SharedParameterReferencedBy-Forward`, `SHARED_PARAMETER_REFERENCED_BY` = `Microsoft.VSTS.TestCase.SharedParameterReferencedBy-Reverse`, `AFFECTS` = `Microsoft.VSTS.Common.Affects-Forward`, `AFFECTED_BY` = `Microsoft.VSTS.Common.Affects-Reverse` |
| `WorkItemState` | `NEW` = `New`, `ACTIVE` = `Active`, `RESOLVED` = `Resolved`, `CLOSED` = `Closed`, `REMOVED` = `Removed`, `APPROVED` = `Approved`, `COMMITTED` = `Committed`, `TO_DO` = `To Do`, `IN_PROGRESS` = `In Progress`, `DONE` = `Done`, `DOING` = `Doing`, `PROPOSED` = `Proposed` |
| `WorkItemStateCategory` | `PROPOSED` = `Proposed`, `IN_PROGRESS` = `InProgress`, `RESOLVED` = `Resolved`, `COMPLETED` = `Completed`, `REMOVED` = `Removed` |
| `WorkItemTypeName` | `EPIC` = `Epic`, `FEATURE` = `Feature`, `BUG` = `Bug`, `TASK` = `Task`, `TEST_CASE` = `Test Case`, `TEST_PLAN` = `Test Plan`, `TEST_SUITE` = `Test Suite`, `USER_STORY` = `User Story`, `ISSUE` = `Issue`, `PRODUCT_BACKLOG_ITEM` = `Product Backlog Item`, `IMPEDIMENT` = `Impediment`, `REQUIREMENT` = `Requirement`, `CHANGE_REQUEST` = `Change Request`, `REVIEW` = `Review`, `RISK` = `Risk` |
| `WorkingDay` | `MONDAY` = `monday`, `TUESDAY` = `tuesday`, `WEDNESDAY` = `wednesday`, `THURSDAY` = `thursday`, `FRIDAY` = `friday`, `SATURDAY` = `saturday`, `SUNDAY` = `sunday` |

---

## Error handling

Every HTTP error raises a subclass of `pyado.exceptions.AzureDevOpsHttpError`,
which carries `status_code` and the ADO error message text:

| Status | Exception |
|---|---|
| 400 | `AzureDevOpsBadRequestError` |
| 401, 403 | `AzureDevOpsAuthError` |
| 404 | `AzureDevOpsNotFoundError` |
| 409 | `AzureDevOpsConflictError` |
| 429 | `AzureDevOpsThrottledError` (has `retry_after_seconds`) |
| 500-599 | `AzureDevOpsServerError` |
| other | `AzureDevOpsHttpError` |

`AzureDevOpsAuthError` is also raised when ADO answers 200 with its sign-in
page (an expired or invalid token).  `AzureDevOpsRefUpdateError` is raised when
a ref update inside an otherwise successful push is rejected, and
`AzureDevOpsSessionError` for misuse of a `TimelineSession` (a missing token,
an expired System token, a refused Stage record).  A 200 response whose body is
not JSON raises `ValueError`.  Pydantic `ValidationError` is raised when a
request model is invalid or when a response does not match its model.

```python
from pyado.exceptions import AzureDevOpsNotFoundError

try:
    item = proj.boards.get_work_item(42)
except AzureDevOpsNotFoundError:
    ...
```

`delete_build_definition` is the exception to "errors raise": it returns `False`
for a 404 (already gone).  A deleted **build** is not a 404 either; `GET` still
answers with `deleted: true`.

Retries: the transport retries GET, PUT and DELETE up to three times on a
connection reset and on HTTP 502, 503 and 504.  POST and PATCH are sent once.
It does not retry on 429 unless you ask for it:

```python
from pyado import AzureDevOpsService, RetryPolicy

svc = AzureDevOpsService(
    org="myorg",
    pat="...",
    retries=RetryPolicy(max_retries=5, backoff_factor=0.5, max_delay=60.0),
)
```

`retries=` mounts a urllib3 `Retry` on the session: HTTP 429 is retried for
every method (the request was rejected, nothing was done), `Retry-After` is
honoured and capped at `max_delay`, and an exhausted retry surfaces as
`AzureDevOpsThrottledError` (with `retry_after_seconds`), not as
`requests.exceptions.RetryError`.  Read errors are not replayed.  Paged listings
retry a throttled page on its own, so a 429 on page N never re-reads pages
1..N-1.  Retries bound each request, not the total time of several calls.

To mount your own adapter instead, pass `session=` and set
`raise_on_status=False` on the `Retry`.  Behind a proxy or custom CA, pass
`trust_env=True` so `HTTPS_PROXY`, `REQUESTS_CA_BUNDLE` and `SSL_CERT_FILE` are
honoured.  Use `with AzureDevOpsService(...) as svc:` (or `svc.close()`) to
release the session.

### Exception hierarchy

## Exception classes

| Class | Base | Description |
|---|---|---|
| `AzureDevOpsError` | `Exception` | Base class for all Azure DevOps errors raised by pyado. |
| `AzureDevOpsHttpError` | `AzureDevOpsError` | An HTTP error response from the Azure DevOps REST API. |
| `AzureDevOpsRefUpdateError` | `AzureDevOpsError` | A git ref update was rejected although the HTTP request succeeded. |
| `AzureDevOpsSessionError` | `AzureDevOpsError` | A timeline session refused an operation before sending a request. |
| `AzureDevOpsAuthError` | `AzureDevOpsHttpError` | HTTP 401 or 403 from the Azure DevOps API (authentication/authorisation). |
| `AzureDevOpsBadRequestError` | `AzureDevOpsHttpError` | HTTP 400 from the Azure DevOps API (malformed or invalid request). |
| `AzureDevOpsConflictError` | `AzureDevOpsHttpError` | HTTP 409 from the Azure DevOps API (conflict with current state). |
| `AzureDevOpsNotFoundError` | `AzureDevOpsHttpError` | HTTP 404 from the Azure DevOps API (resource not found). |
| `AzureDevOpsServerError` | `AzureDevOpsHttpError` | HTTP 5xx from the Azure DevOps API (server-side failure). |
| `AzureDevOpsThrottledError` | `AzureDevOpsHttpError` | HTTP 429 from the Azure DevOps API (rate limited). |

---

## Gotchas

General behaviour of the library and of ADO.  Gotchas 11 onwards cover the
timeline.

1. **Variable group updates need the project references.**  A
   `VariableGroupUpdateRequest` must carry `variable_group_project_references`
   exactly as read from the GET (`VariableGroupInfo.variable_group_refs`), or ADO
   cannot tell which projects the group belongs to.  The OOP `VariableGroup`
   methods (`set_variable`, `unset_variable`, `update`) do this for you.

2. **Secret variable values come back as `None`.**  You can write a new secret
   value but never read it back, so a read-modify-write of a whole group
   blanks the secrets you did not set again.

3. **Missing files.**  `Repository.get_file_by_branch` / `get_file_by_commit`
   and `get_file_bytes_by_*` return `None` for an absent file (or branch)
   instead of raising; an existing empty file is `""` / `b""`.  Use `check_file_exists_by_*` to test for presence.

4. **Other hosts.**  The profile API lives on `app.vssps.visualstudio.com`; get
   its call with `raw.get_profile_api_call(session)`.  Releases (`vsrm`), the
   audit log (`auditservice`) and graph/identity (`vssps`) are also separate
   hosts; the functions switch hosts themselves.

5. **`$expand` for work items.**  `get_work_item` takes
   `expand=WorkItemExpand.RELATIONS` (or `ALL`).  A batch fetch with a field list
   does not return relations regardless of the fields requested.  The OOP
   `WorkItem` keeps the expand it was fetched with and reuses it on
   `refresh()`.

6. **Pushes need the current HEAD.**  `Repository.push_commits` and
   `raw.post_push` take the branch's current commit as `old_object_id`
   (`raw.make_ref_update(branch, old_commit)`; `ZERO_SHA` for a new branch).
   Read it immediately before pushing: if the branch moved, ADO rejects the push
   (`AzureDevOpsRefUpdateError`).  `Repository.commit_file_upsert` does this for
   one file.

7. **Thread anchors.**  `PullRequest.add_thread(content, file_path=None,
   line=None)`: passing `line` without `file_path` raises `ValueError` before any
   request.

8. **Search criteria.**  `PullRequestSearchCriteria` fields are the bare
   parameter names; the `searchCriteria.` prefix is added for you.  A list call
   without a `status` returns **active** pull requests only, not all of them.

9. **Two ways to queue a run.**  `ProjectPipelines.start_build(pipeline_id, ...)`
   uses the Build API (`BuildQueueRequest`, with `parameters` as build
   variables); `Pipeline.start_run(...)` / `raw.post_pipeline_run` use the
   Pipelines API (`PipelineRunRequest`, with `template_parameters`,
   `resources`, `stages_to_skip`).  For a YAML pipeline's `parameters:` use the
   second.  `Pipeline.preview(...)` compiles the YAML without running it.

10. **Completing a pull request** needs the source branch's current head:
    `PullRequest.complete(last_merge_source_commit, completion_options=...)`,
    where the commit is `pr.info.last_merge_source_commit.commit_id` after a
    `refresh()`.  The default `PullRequestCompletionOptions` squash-merges **and
    deletes the source branch**; pass options explicitly if you do not want
    that.  The same defaults apply when options are given to
    `create_pull_request`.

11. **`issues` is replace-in-full on dynamic records, and `[]` does not clear.**
    Sending a non-empty `issues` list replaces the whole list while the
    record is `inProgress`.  Omitting the field preserves the issues, and
    sending `issues=[]` is silently ignored (it does *not* clear them) - in
    particular on completed dynamic records and on native records.  To add a
    single issue without losing others, read the record's current `issues`,
    append, and PATCH the whole list.

12. **`hub_name` is a plain string `"build"`** for YAML pipelines -
    **lowercase**.  Use the value of `SYSTEM_HOSTTYPE` directly, or
    hard-code `"build"`.  Release Management pipelines use `"rm"`.

13. **`plan_id` equals `timeline_id`** in standard YAML pipelines - they
    share the same UUID.  Pass the value of `SYSTEM_PLANID` (or equivalently
    `SYSTEM_TIMELINEID`) for both constructor parameters.

14. **`SYSTEM_COLLECTIONID` ≠ `SYSTEM_TEAMPROJECTID`.** The distributed-task
    URL must be scoped to the project UUID (`SYSTEM_TEAMPROJECTID`).  Using
    `SYSTEM_COLLECTIONID` (the organisation UUID) silently targets the wrong
    resource and returns HTTP 400 or 404.

15. **Dynamic records have no log attached.**  A record you create has no
    log; a native task already has one.  To write output for your own record:
    POST `plans/{plan_id}/logs` to allocate a log id, PATCH the record's `log`
    field to attach it, then POST to `plans/{plan_id}/logs/{log_id}` to append
    (`TimelineSession.append_log(..., create=True)` does all three).  Feed
    lines never go into a log.

16. **Completing the step does not finish child records.**  `TaskCompleted`
    only unblocks the pipeline.  Records you created and left `inProgress` end
    with the **build's** result when the build ends (`completed`, `failed` in a
    failed build even under a job that succeeded; `pending` ones become
    `abandoned`), so a crashed writer looks successful in a successful build.
    Call `TimelineSession.finish` on each child first.

17. **The `System.AccessToken` expires at issue time + the issuing job's
    `timeoutInMinutes` + 15 minutes**, not after a
    fixed ~20 minutes.  The
    token is a JWT with two expiries: the top-level `exp` (about 24 h 5 min)
    and a nested `xms_attr.<id>.ado_exp`; the nested one governs.
    Timeouts of 1/2/5/10/20/40/60 minutes give 16/17/20/25/35/55/75 minutes.
    The default 60-minute timeout therefore gives about 75 minutes.  Decode
    the nested claim (recursively) to read it; a top-level-only decode misses
    it.

18. **Past the nested expiry every call returns HTTP 401**, reads included,
    while the PAT keeps working.  The token is not tied to the build: it kept
    working for about 10 minutes after its build had ended.  A long-running
    external workflow must therefore send everything that needs the System
    token (see 19) before the expiry, or obtain a fresh token.

19. **`TaskCompleted` needs the System token.**  With a PAT it fails with
    HTTP 500 ("session not found"); with the System token it returns 204 and
    the pipeline continues.  Use `task_id=record.id` and
    `job_id=record.parent_id` of the step's own timeline record.  For an
    `InvokeRESTAPI` step on a `server` job, find that record by its display
    name: `SYSTEM_TASKINSTANCEID` is not reliably set and `SYSTEM_JOBID` is not
    that step's job.

20. **Feed goes to the Job record, not the Task record.**  Post to
    `.../records/{job_id}/feed`.  A line posted to the job renders in the open
    pipeline view within ~0.2 s (median; 1.6 s at most) and is never stored: a
    reload or navigation discards it.  Posting to the task record is accepted
    (204) and delivered, but its line is shown only at the next redraw of the
    pane (an earlier note said "late, in batches" and a later one "never": the
    first was closer).  The page has one buffer for all feed lines; see 28.

21. **A native task already has its log attached** when it first shows
    `inProgress`; a record you create has none.  For your own records, the
    allocate / attach / append order is not enforced: an append before the
    attach is accepted and kept.  Parallel appends are all kept but their
    order is not preserved.  Appended text renders in the portal after a
    reload, not live: a pane that is already open never shows it (45 s
    watched; a record touch or selecting the row again does not help).

22. **Log appends must use `Content-Type: application/octet-stream` to work
    with a PAT.**  `text/plain` and `application/json` return HTTP 400 for a
    PAT, while the System token accepts all three.  `post_job_logs` already
    sends `octet-stream`.

23. **Writes are last-writer-wins.**  Parallel PATCHes of one record all
    return 200 and the last one stands (no merge of `issues`); the same `id`
    twice in one batch returns HTTP 500; `parent_id` cannot be changed (the
    PATCH returns 200 and is ignored).  A non-empty `issues` list replaces the
    existing list on native records too; `[]` is ignored.  One PATCH accepted
    2000 records.

24. **Which dynamic records the portal draws** (Stage -> Job -> Task only):
    a Task under any Job (also a finished or another job) is shown; a Job
    under a *native Phase* is shown with its tasks (parallel jobs work); a Job
    under a Stage or under another Job gets no row and its tasks appear one
    level up; a Phase, a Task under a Phase or Stage, and Job > Job > Job > Job
    are not drawn.  **A dynamic Stage record is stored, has no row and makes
    the build's results page show "Build not found"** (no summary, tabs or
    Errors/Warnings), also after the build ends; never write one.  A Job under
    a native Phase is also listed on the stage card and in the Jobs tab.  Task
    nesting is drawn two levels deep.  Status changes repaint within ~0.5 s with
    no reload, in any direction.


25. **Records are addressed by id and creating an existing id overwrites it.**
    A PATCH that carries an existing `id` updates that record's name and state
    (no duplicate, also under parallel calls, and regardless of upper/lower
    case); `type` and `parent_id` stay as first created.  A partial PATCH for
    an id that does not exist returns HTTP 400, so a new record needs a full
    body (`name`, `type`, `parent_id`, `state`).  A re-created record keeps its
    old `result` (`null` does not clear it), so give a rerun a new id.  A
    native record's id is not protected **by ADO**: writing it renames the
    native record (`TimelineSession` refuses such an id).

26. **Console lines are formatting only.**  `##[error]` / `##[warning]` colour a
    line (red / orange; `##[debug]` purple, `##[info]` grey), `##[group]` folds
    the lines up to `##[endgroup]`, and ANSI colour codes work.  The log and the
    feed use the same renderer.  None of this creates an issue: `##[error]`,
    `##[warning]` and `##vso[task.logissue ...]` leave the error and warning
    counts and the Errors/Warnings tabs unchanged, and other `##vso[...]`
    commands are shown as plain text.  Only the record's `issues` field
    reports problems.  Keep `##[section]`, `##[command]` and `##[group]` at the very start of the
    line and use each at most once per line: they hide their marker and keep
    the rest, but anything before the marker makes the viewer cut about nine
    characters, and a second marker of the same type later in the line cuts
    the text before it.  `##[error]`, `##[warning]`, `##[debug]` and
    `##[info]` can appear anywhere.  In the log a carriage return splits the
    line and drops the text before it; in the feed it starts a new line and
    loses nothing.  256-colour ANSI codes are ignored.  A `##[group]` is
    collapsed in the log and **expanded in the feed**.  Otherwise feed and log
    gave the same class and the same visible text for every one of 130 shapes.

27. **After a stage retry the old job and its records are gone from the
    current timeline.**  The retried stage gets new job and task ids; the old
    ones move into a sub-timeline listed in `previous_attempts`.  A writer
    that cached the old job id still gets HTTP 200 but the record lands under
    the swept job and is never shown, so re-resolve the job id for every call.
    Chosen record ids from the earlier attempt can be created again under the
    new job.

28. **Feed has one buffer per page, shown in every task pane.**  The portal
    opens one SignalR subscription per page (`BuildDetailHub.WatchBuild` for
    the build) and receives every feed post as
    `logConsoleLines {lines, timelineRecordId, stepRecordId}`; `stepRecordId` is
    the zero GUID unless the body carries `stepId`, and the pane ignores it.
    The page appends every line, whichever record it was posted to, to one
    buffer.  Measured with two jobs x two tasks x two subtasks (14 producers,
    1 line per second in total, 10 s on each of the 14 rows, two passes):
    every task and subtask pane showed the lines of **all** 14 producers, both
    jobs, all levels; a job row showed none and selecting it restarted the
    buffer.  So a task or job cannot be addressed: put job and task into the
    text.  **A pane redraws** when a row is selected (all lines received so far
    appear) and when a line for the **selected row's own job** arrives (22 of
    24 visits); that redraw also shows what arrived for other records before
    it, not what arrives after it.  To make lines visible without a click, send
    a line to the job.  A virtual task inside a native agent job works the same
    and shares the buffer with the agent's live log.  Feed validates nothing:
    unknown record, another plan, the plan id, a completed or pending task all
    answer 204; a project name instead of the GUID in the URL answers 400.

29. **Feed size and shape.**  300 and 1000 lines in one call, 20 000- and
    200 000-character lines, 20 posts in a row: all drawn in full.  `count` is
    ignored (three values with `count=1` drew three lines).  An empty list or
    an empty string answers 204.  Lines sent after the record or its job was
    completed were not seen in the measured runs.  A reload, a new tab, or a page
    opened later shows nothing of earlier lines (the buffer starts at page
    load).  Earlier single-row experiments, in which re-selecting a row
    sometimes brought lines back and sometimes not, are only partly explained
    by the rule in 28.

30. **Log of a virtual task.**  Allocate, attach and append all work (200).
    The pane reads the log when the page loads, so appended text is invisible
    in an open pane (gotcha 21) and visible on a fresh page, also text appended
    after the task was completed with a PATCH.  A task completed as `skipped`
    shows **no log** on a fresh page either, although the log API returns it.
    The banner "Final logs are missing" did not appear for running virtual
    tasks, with or without a log.

31. **`TaskCompleted` is for the agentless step only.**  For a virtual record
    (task id and its job id) ADO answers HTTP 500 `The orchestration session
    ….cmdline1 not found` and the record stays `inProgress`.  Complete virtual
    records with a record PATCH (`TimelineSession.finish`): `succeeded`,
    `failed` and `skipped` showed as Success, Failed and Skipped.
