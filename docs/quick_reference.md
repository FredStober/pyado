# pyado Public API Reference

One-page signature summary of every public symbol.
For prose explanations and worked examples see [usage.md](usage.md).
For the complete agent reference (gotchas, type details, enums) see [AGENT.md](AGENT.md).

---

## Imports

```python
import pyado  # raw layer + AzureDevOpsService
from pyado.oop import AzureDevOpsService  # preferred OOP entry point
```

---

## OOP Layer (`pyado.oop`)

The OOP layer is the recommended interface. All classes are importable from
`pyado.oop`. Objects form a hierarchy:

```
AzureDevOpsService → Organization → Project → Repository → PullRequest
                                             → WorkItem
                                             → Build  ←→  Pipeline
                                             → Pipeline → PipelineRun
                                             → VariableGroup
                                             → Team
                                             → Iteration / Area
```

Navigation up the hierarchy (`.project`, `.repo`, `.org`) is always zero-cost.

---

### `AzureDevOpsService`

Entry point and object cache. Resolves auth from explicit args or env vars.

```python
AzureDevOpsService(
    *,
    org: str | None = None,           # bare org name (or AZURE_DEVOPS_ORG / SYSTEM_TEAMFOUNDATIONCOLLECTIONURI)
    org_url: str | None = None,       # full URL, e.g. "https://dev.azure.com/myorg"
    pat: str | None = None,           # personal access token (or AZURE_DEVOPS_EXT_PAT)
    credential: TokenCredential | None = None,  # azure-identity credential
    session: requests.Session | None = None,    # custom SSL/trust-store session
)
```

| Member | Signature | Description |
|---|---|---|
| `.org` | `-> Organization` | Organisation singleton (zero-cost after first call) |
| `.api_call` | `-> ApiCall` | Org-level API call for direct `pyado.raw` use |
| `.refresh()` | `-> None` | Clear all cached objects |

---

### `Organization`

Obtained via `AzureDevOpsService.org`.

| Method | Signature | Description |
|---|---|---|
| `.api_call` | `-> ApiCall` | Org-level API call |
| `.get_project(name)` | `(str) -> Project` | Fetch project by name (cached) |
| `.iter_projects()` | `-> Iterator[Project]` | Iterate all projects in the org |
| `.get_connection_data()` | `-> ConnectionData` | Org metadata + authenticated user |
| `.get_my_profile()` | `-> UserProfile` | Profile of the authenticated user |
| `.get_identities(descriptors)` | `(list[str]) -> list[IdentityInfo]` | Resolve subject descriptors |
| `.iter_graph_groups()` | `-> Iterator[GraphGroup]` | All graph groups in the org |

---

### `Project`

Obtained via `Organization.get_project` / `Organization.iter_projects`.

**Properties** (lazy-fetched on first access unless noted):

| Property | Type | Description |
|---|---|---|
| `.name` | `str` | Project name - always known, no API call |
| `.id` | `ProjectId` | Project UUID (lazy-fetched if not supplied) |
| `.info` | `ProjectInfo` | Full project data (lazy-fetched) |
| `.api_call` | `ApiCall` | Project-level API call |
| `.org` | `Organization` | Parent org - zero-cost |

**Methods** on `Project` itself:

| Method | Returns | Description |
|---|---|---|
| `.get_dashboard(dashboard_id: UUID, team: Team \| None = None)` | `-> Dashboard` | Return a specific dashboard by ID. |
| `.get_default_team()` | `-> Team` | Return the default team for this project. |
| `.get_process_info()` | `-> ProcessDetail` | Return process detail for this project's work process template. |
| `.iter_dashboards(team: Team \| None = None)` | `-> Iterator[Dashboard]` | Iterate over all dashboards in this project. |
| `.iter_teams()` | `-> Iterator[Team]` | Iterate over all teams in this project. |
| `.iter_wikis()` | `-> Iterator[Wiki]` | Iterate over all wikis in this project. |
| `.list_dashboards(team: Team \| None = None)` | `-> list[Dashboard]` | Return dashboards in this project as a list. |
| `.list_teams()` | `-> list[Team]` | Return all teams in this project as a list. |
| `.list_wikis()` | `-> list[Wiki]` | Return all wikis in this project as a list. |
| `.refresh()` | `-> None` | Discard cached project info and stale child-scope cache entries. |

Everything else lives on four section objects, which are properties of `Project`:

#### `Project.repos` (`ProjectRepos`)

| Method | Returns | Description |
|---|---|---|
| `.get_pull_request(pr_id: int, repo_id: UUID \| None = None)` | `-> PullRequest` | Return a PR wrapper by ID. |
| `.get_repository(name: str)` | `-> Repository` | Return a wrapper for a repository by name. |
| `.get_repository_by_id(repo_id: UUID)` | `-> Repository` | Return a wrapper for a repository by UUID. |
| `.iter_active_prs(*, expand: str \| None = None)` | `-> Iterator[PullRequest]` | Iterate over all active pull requests in the project. |
| `.iter_branches(repo_name: str)` | `-> Iterator[Branch]` | Iterate over branches in a named repository. |
| `.iter_git_tags(repo_name: str)` | `-> Iterator[Tag]` | Iterate over git tags in a named repository. |
| `.iter_pull_requests(status: PullRequestStatus \| None = None, *, criteria: PullRequestSearchCriteria \| None = None, expand: str \| None = None)` | `-> Iterator[PullRequest]` | Iterate over pull requests across all repositories in the project. |
| `.iter_repositories()` | `-> Iterator[Repository]` | Iterate over all repositories in the project. |
| `.list_active_prs(*, expand: str \| None = None)` | `-> list[PullRequest]` | Return all active pull requests in the project as a list. |
| `.list_branches(repo_name: str)` | `-> list[Branch]` | Return all branches in a named repository as a list. |
| `.list_git_tags(repo_name: str)` | `-> list[Tag]` | Return all git tags in a named repository as a list. |
| `.list_pull_requests(status: PullRequestStatus \| None = None, *, criteria: PullRequestSearchCriteria \| None = None, expand: str \| None = None)` | `-> list[PullRequest]` | Return all pull requests in the project as a list. |
| `.list_repositories()` | `-> list[Repository]` | Return all repositories in the project as a list. |

#### `Project.boards` (`ProjectBoards`)

| Method | Returns | Description |
|---|---|---|
| `.add_team_iteration(team_name: str, iteration_id: UUID)` | `-> None` | Assign an existing iteration node to a team. |
| `.add_test_cases(plan_id: int, suite_id: int, requests: list[TestCaseAddRequest])` | `-> list[TestCaseInfo]` | Add existing Test Case work items to a static suite. |
| `.create_area(name: str, parent_path: str \| None = None)` | `-> Area` | Create a new area node under a parent path. |
| `.create_iteration(name: str, parent_path: str \| None = None, *, start_date: date \| None = None, finish_date: date \| None = None)` | `-> Iteration` | Create a new iteration node under a parent path. |
| `.create_test_plan(request: TestPlanCreateRequest)` | `-> TestPlanInfo` | Create a test plan (needs the Test Plans access level). |
| `.create_test_suite(plan_id: int, request: TestSuiteCreateRequest)` | `-> TestSuiteInfo` | Create a test suite in a plan. |
| `.create_work_item(ticket_type: str, fields: dict[str, Any], relations: list[WorkItemRelation] \| None = None, *, multiline_fields_format: dict[str, TextFormat] \| None = None)` | `-> WorkItem` | Create a new work item in the project. |
| `.delete_test_plan(plan_id: int)` | `-> None` | Delete a test plan together with its suites. |
| `.delete_test_suite(plan_id: int, suite_id: int)` | `-> None` | Delete a test suite. |
| `.get_area_node(path: str \| None = None, *, depth: int = 1)` | `-> Area` | Return the area classification node tree for the project. |
| `.get_iteration_node(path: str \| None = None, *, depth: int = 1)` | `-> Iteration` | Return the iteration classification node tree for the project. |
| `.get_query_folder(folder_id: str, *, depth: int = 1, expand: WorkItemQueryExpand = <WorkItemQueryExpand.ALL: 'all'>)` | `-> WorkItemQuery` | Return a specific query folder by ID. |
| `.get_query_tree(*, depth: int = 2, expand: WorkItemQueryExpand = <WorkItemQueryExpand.ALL: 'all'>)` | `-> list[WorkItemQuery]` | Return the root-level query folders for the project. |
| `.get_team(name: str)` | `-> Team` | Return a specific team by name. |
| `.get_team_by_id(team_id: str)` | `-> Team` | Return a specific team by ID. |
| `.get_team_field_settings(team_name: str)` | `-> TeamFieldSettings` | Return the default area path and assigned area paths for a team. |
| `.get_test_plan(plan_id: int)` | `-> TestPlanInfo` | Return one test plan. |
| `.get_work_item(work_item_id: int)` | `-> WorkItem` | Return a wrapper for a specific work item. |
| `.get_work_item_type(name: str)` | `-> WorkItemType` | Return a specific work item type by display name. |
| `.iter_team_sprint_iterations(team_name: str, *, timeframe_filter: SprintIterationTimeframe \| None = None)` | `-> Iterator[SprintIterationInfo]` | Iterate over sprint iterations for a team. |
| `.iter_teams()` | `-> Iterator[Team]` | Iterate over all teams in this project. |
| `.iter_test_cases(plan_id: int, suite_id: int)` | `-> Iterator[TestCaseInfo]` | Iterate over the test cases of a suite. |
| `.iter_test_plans(*, owner: str \| None = None, active_only: bool = False)` | `-> Iterator[TestPlanInfo]` | Iterate over the test plans of the project. |
| `.iter_test_suites(plan_id: int, *, as_tree: bool = False)` | `-> Iterator[TestSuiteInfo]` | Iterate over the test suites of a plan. |
| `.iter_work_item_type_categories()` | `-> Iterator[WorkItemTypeCategoryInfo]` | Iterate over work item type category definitions in this project. |
| `.iter_work_item_types()` | `-> Iterator[WorkItemType]` | Iterate over all work item type definitions in this project. |
| `.iter_work_items(query: str)` | `-> Iterator[WorkItem]` | Iterate over work items matching a WIQL query. |
| `.iter_work_items_by_ids(ids: list[int], *, expand: WorkItemExpand \| None = <WorkItemExpand.RELATIONS: 'relations'>)` | `-> Iterator[WorkItem]` | Iterate over multiple work items by ID using a single API call. |
| `.iter_work_items_by_query_id(query_id: str)` | `-> Iterator[WorkItem]` | Iterate over the work items returned by a saved query. |
| `.list_team_field_values(team_name: str)` | `-> list[TeamFieldValue]` | Return the area-path field configuration for a team. |
| `.list_team_sprint_iterations(team_name: str, *, timeframe_filter: SprintIterationTimeframe \| None = None)` | `-> list[SprintIterationInfo]` | Return sprint iterations for a team as a list. |
| `.list_teams()` | `-> list[Team]` | Return all teams in the project as a list. |
| `.list_test_cases(plan_id: int, suite_id: int)` | `-> list[TestCaseInfo]` | Return the test cases of a suite as a list. |
| `.list_test_plans(*, owner: str \| None = None, active_only: bool = False)` | `-> list[TestPlanInfo]` | Return the test plans of the project as a list. |
| `.list_test_suites(plan_id: int, *, as_tree: bool = False)` | `-> list[TestSuiteInfo]` | Return the test suites of a plan as a list. |
| `.list_work_item_type_categories()` | `-> list[WorkItemTypeCategoryInfo]` | Return all work item type category definitions as a list. |
| `.list_work_item_types()` | `-> list[WorkItemType]` | Return all work item type definitions in this project as a list. |
| `.list_work_items(query: str)` | `-> list[WorkItem]` | Return all work items matching a WIQL query as a list. |
| `.list_work_items_by_ids(ids: list[int], *, expand: WorkItemExpand \| None = <WorkItemExpand.RELATIONS: 'relations'>)` | `-> list[WorkItem]` | Fetch multiple work items by ID in a single API call. |
| `.list_work_items_by_query_id(query_id: str)` | `-> list[WorkItem]` | Return the work items returned by a saved query as a list. |
| `.send_mail(subject: str, note: str, recipients: list[UUID], *, work_item_ids: list[int] \| None = None, wiql: str \| None = None, fields: list[str] \| None = None, cc: list[UUID] \| None = None)` | `-> None` | Mail a list of work items through the ADO work item mail service. |

#### `Project.pipelines` (`ProjectPipelines`)

| Method | Returns | Description |
|---|---|---|
| `.approve(approval_id: str, *, comment: str = '')` | `-> None` | Approve a pending pipeline environment approval. |
| `.create_environment(name: str, *, description: str \| None = None)` | `-> Environment` | Create a pipeline environment. |
| `.create_pipeline(name: str, *, repository: 'Repository', yaml_path: str, branch: str, folder: str \| None = None, queue: AgentQueue \| None = None, report_build_status: bool = False)` | `-> Pipeline` | Create a YAML pipeline definition. |
| `.create_release(request: ReleaseStartRequest)` | `-> ReleaseInfo` | Create a release from a release definition. |
| `.create_service_endpoint(request: ServiceEndpointCreateRequest)` | `-> ServiceEndpoint` | Create a new service connection in the project. |
| `.create_task_group(request: TaskGroupCreateRequest)` | `-> TaskGroup` | Create a new task group in the project. |
| `.create_variable_group(name: str, variables: dict[str, VariableInfo], *, description: str \| None = None, var_group_type: str = 'Vsts', provider_data: Any = None)` | `-> VariableGroup` | Create a new variable group in the project. |
| `.delete_release(release_id: int)` | `-> None` | Delete a release (fails while a stage is pending or in progress). |
| `.delete_release_definition(definition_id: int)` | `-> None` | Delete a release definition (delete its releases first). |
| `.get_agent_queue(name: str)` | `-> AgentQueue` | Return an agent queue by name. |
| `.get_agent_queue_by_id(queue_id: int)` | `-> AgentQueue` | Return an agent queue by numeric ID. |
| `.get_build(build_id: int)` | `-> Build` | Return a build by numeric ID. |
| `.get_build_details(build_id: int, *, expand: BuildExpand \| None = None)` | `-> 'BuildDetails'` | Return raw BuildDetails for a build ID. |
| `.get_build_with_expand(build_id: int, expand: BuildExpand)` | `-> Build` | Return a build with a specific expand mode. |
| `.get_environment(name: str)` | `-> Environment` | Return a pipeline environment by name. |
| `.get_environment_by_id(environment_id: int)` | `-> Environment` | Return a pipeline environment by numeric ID. |
| `.get_latest_build(pipeline_id: int, *, branch_name: str \| None = None)` | `-> Build \| None` | Return the most recent build for a pipeline, or ``None``. |
| `.get_pipeline(name: str)` | `-> Pipeline` | Return a pipeline by name. |
| `.get_pipeline_by_id(pipeline_id: int)` | `-> Pipeline` | Return a pipeline by numeric ID. |
| `.get_release(release_id: int, *, expand: ReleaseExpands \| None = None)` | `-> ReleaseInfo` | Return one classic release. |
| `.get_run(pipeline_id: int, run_id: int)` | `-> PipelineRun` | Return a specific pipeline run by ID. |
| `.get_service_endpoint(name: str)` | `-> ServiceEndpoint` | Return a service connection by name. |
| `.get_service_endpoint_by_id(endpoint_id: UUID)` | `-> ServiceEndpoint` | Return a service connection by UUID. |
| `.get_task_group(name: str)` | `-> TaskGroup` | Return a task group by name. |
| `.get_task_group_by_id(task_group_id: UUID)` | `-> TaskGroup` | Return a task group by UUID. |
| `.get_variable_group(name: str)` | `-> 'VariableGroup'` | Return a variable group by name. |
| `.get_variable_group_by_id(variable_group_id: int)` | `-> 'VariableGroup'` | Return a variable group by numeric ID. |
| `.iter_agent_queues()` | `-> Iterator[AgentQueue]` | Iterate over all agent queues in the project. |
| `.iter_approvals(state: PipelineApprovalStatus \| None = None)` | `-> Iterator[PipelineApproval]` | Iterate over pipeline environment approvals in the project. |
| `.iter_builds(*, definition_id: int \| None = None, status_filter: BuildStatus \| None = None, branch_name: str \| None = None, top: int \| None = None)` | `-> Iterator[Build]` | Iterate over builds in the project. |
| `.iter_environments()` | `-> Iterator[Environment]` | Iterate over all pipeline environments in the project. |
| `.iter_pipeline_definitions(*, name_filter: str \| None = None)` | `-> Iterator[PipelineDefinitionInfo]` | Iterate over pipeline definitions (Build API) in the project. |
| `.iter_pipelines()` | `-> Iterator[Pipeline]` | Iterate over all pipeline definitions in the project. |
| `.iter_release_definitions(*, search_text: str \| None = None, top: int \| None = None, expand: ReleaseDefinitionExpands \| None = None, query_order: ReleaseDefinitionQueryOrder \| None = None, path: str \| None = None, exact_name_match: bool = False)` | `-> Iterator[ReleaseDefinitionInfo]` | Iterate over classic release definitions. |
| `.iter_releases(*, definition_id: int \| None = None, status: ReleaseStatus \| None = None, top: int \| None = None, expand: ReleaseExpands \| None = None, created_by: str \| None = None, min_created_time: datetime \| None = None, max_created_time: datetime \| None = None, query_order: ReleaseQueryOrder \| None = None, search_text: str \| None = None, source_branch: str \| None = None)` | `-> Iterator[ReleaseInfo]` | Iterate over classic releases, newest first by default. |
| `.iter_runs(pipeline_id: int, *, top: int \| None = None)` | `-> Iterator[PipelineRun]` | Iterate over all runs of a specific pipeline. |
| `.iter_service_endpoints()` | `-> Iterator[ServiceEndpoint]` | Iterate over all service connections in the project. |
| `.iter_task_groups()` | `-> 'Iterator[TaskGroup]'` | Iterate over all task groups in the project. |
| `.iter_variable_groups()` | `-> 'Iterator[VariableGroup]'` | Iterate over all variable groups in the project. |
| `.list_agent_queues()` | `-> list[AgentQueue]` | Return all agent queues in the project as a list. |
| `.list_approvals(state: PipelineApprovalStatus \| None = None)` | `-> list[PipelineApproval]` | Return pipeline environment approvals as a list. |
| `.list_builds(*, definition_id: int \| None = None, status_filter: BuildStatus \| None = None, branch_name: str \| None = None, top: int \| None = None)` | `-> list[Build]` | Return builds in the project as a list. |
| `.list_environments()` | `-> list[Environment]` | Return all pipeline environments in the project as a list. |
| `.list_pipeline_definitions(*, name_filter: str \| None = None)` | `-> list[PipelineDefinitionInfo]` | Return pipeline definitions in the project as a list. |
| `.list_pipelines()` | `-> list[Pipeline]` | Return all pipeline definitions in the project as a list. |
| `.list_release_definitions(*, search_text: str \| None = None, top: int \| None = None, expand: ReleaseDefinitionExpands \| None = None, query_order: ReleaseDefinitionQueryOrder \| None = None, path: str \| None = None, exact_name_match: bool = False)` | `-> list[ReleaseDefinitionInfo]` | Return classic release definitions as a list. |
| `.list_releases(*, definition_id: int \| None = None, status: ReleaseStatus \| None = None, top: int \| None = None, expand: ReleaseExpands \| None = None, created_by: str \| None = None, min_created_time: datetime \| None = None, max_created_time: datetime \| None = None, query_order: ReleaseQueryOrder \| None = None, search_text: str \| None = None, source_branch: str \| None = None)` | `-> list[ReleaseInfo]` | Return classic releases as a list. |
| `.list_runs(pipeline_id: int, *, top: int \| None = None)` | `-> list[PipelineRun]` | Return all runs of a specific pipeline as a list. |
| `.list_service_endpoints()` | `-> list[ServiceEndpoint]` | Return all service connections in the project as a list. |
| `.list_task_groups()` | `-> 'list[TaskGroup]'` | Return all task groups in the project as a list. |
| `.list_variable_groups()` | `-> 'list[VariableGroup]'` | Return all variable groups in the project as a list. |
| `.reject(approval_id: str, *, comment: str = '')` | `-> None` | Reject a pending pipeline environment approval. |
| `.start_build(pipeline_id: int, *, source_branch: str \| None = None, source_version: str \| None = None, parameters: dict[str, str] \| None = None)` | `-> Build` | Queue a new build run for a pipeline. |
| `.update_release_environment(release_id: int, environment_id: int, request: ReleaseEnvironmentUpdate)` | `-> ReleaseEnvironmentInfo` | Update a release environment (e.g. start a deployment). |

#### `Project.settings` (`ProjectSettings`)

| Method | Returns | Description |
|---|---|---|
| `.create_policy_configuration(request: PolicyConfigurationRequest)` | `-> PolicyConfiguration` | Create a new branch policy configuration in this project. |
| `.get_policy_configuration(config_id: int)` | `-> PolicyConfiguration` | Return a specific branch policy configuration by numeric ID. |
| `.get_policy_type(type_id: UUID)` | `-> PolicyType` | Return a specific policy type by UUID. |
| `.get_process_info()` | `-> ProcessDetail` | Return the process template for this project. |
| `.get_project_info()` | `-> ProjectInfo` | Return the raw project information record. |
| `.iter_policy_configurations()` | `-> Iterator[PolicyConfiguration]` | Iterate over all branch policy configurations in this project. |
| `.iter_policy_types()` | `-> Iterator[PolicyType]` | Iterate over all available policy types in this project. |
| `.list_policy_configurations()` | `-> list[PolicyConfiguration]` | Return all branch policy configurations as a list. |
| `.list_policy_types()` | `-> list[PolicyType]` | Return all available policy types in this project as a list. |

---

### `Repository`

Obtained via `Project.get_repository` / `Project.iter_repositories`.

**Properties**:

| Property | Type | Description |
|---|---|---|
| `.id` | `RepositoryId` | Repository UUID |
| `.name` | `str` | Repository name |
| `.default_branch` | `str \| None` | Default branch ref (e.g. `"refs/heads/main"`) |
| `.web_url` | `ADOUrl` | Web URL in the ADO portal |
| `.info` | `RepositoryInfo` | Full repository data |
| `.api_call` | `ApiCall` | Repository-level API call |
| `.project` | `Project` | Parent project - zero-cost |
| `.org` | `Organization` | Parent org - zero-cost |

**Methods**:

| Method | Signature | Description |
|---|---|---|
| `.refresh()` | `-> None` | Re-fetch repository info |
| `.get_pull_request(pull_request_id)` | `(int) -> PullRequest` | Single PR by ID |
| `.iter_pull_requests(status, *, criteria)` | `-> Iterator[PullRequest]` | PRs with optional criteria |
| `.create_pull_request(title, source_branch, target_branch, *, description, completion_options)` | `-> PullRequest` | Create new PR |
| `.get_pr_for_commit(sha)` | `(str) -> PullRequest \| None` | First active PR whose source contains *sha* |
| `.get_pr_for_branch(source_branch)` | `(str) -> PullRequest \| None` | First active PR for a source branch |
| `.get_file_by_branch(path, branch)` | `(str, str) -> str` | File content at branch tip |
| `.get_file_by_commit(path, commit)` | `(str, str) -> str` | File content at commit SHA |
| `.get_file_bytes_by_branch(path, branch)` | `-> bytes \| None` | Raw file bytes at branch tip |
| `.get_file_bytes_at_commit(path, commit)` | `-> bytes \| None` | Raw file bytes at commit SHA |
| `.iter_refs(name_filter, name_contains)` | `-> Iterator[GitRef]` | Git refs with optional filters |
| `.create_branch(name, from_commit)` | `-> None` | Create new branch at commit SHA |
| `.delete_branch(name, current_commit)` | `-> None` | Delete branch (optimistic-concurrency check) |
| `.iter_commits(*, item_path, top, branch)` | `-> Iterator[Commit]` | Commits with optional filters |
| `.get_commit(sha)` | `(str) -> Commit` | Single commit by SHA |
| `.get_default_branch_commit()` | `-> Commit` | HEAD commit of the default branch |
| `.get_last_commit_touching_file(path, before_commit)` | `-> CommitId` | Most recent commit touching a file |
| `.iter_commit_diff(base_commit, target_commit)` | `-> Iterator[GitCommitChange]` | File changes between two commits (paginated) |
| `.get_statistics(branch)` | `(str) -> BranchStatistics` | Ahead/behind counts for a branch |
| `.list_acl()` | `-> list[AccessControlList]` | Repository access control lists |
| `.commit(branch, message, changes)` | `(str, str, list[AddFile\|EditFile\|DeleteFile\|RenameFile]) -> GitPushResult` | Push a single commit |
| `.commit_file_delete(branch, path, message)` | `-> GitPushResult` | Delete a file in one commit |
| `.commit_file_rename(branch, old_path, new_path, message)` | `-> GitPushResult` | Rename/move a file in one commit |
| `.push_commits(ref_updates, commits)` | `-> GitPushResult` | Low-level multi-commit push |
| `.make_ref_update(branch)` | `(str) -> GitPushRefUpdate` | Ref-update entry with current HEAD SHA |

---

### `PullRequest`

Obtained via `Repository.get_pull_request`, `Repository.iter_pull_requests`,
`Repository.create_pull_request`, `Project.get_pull_request`,
`Project.iter_pull_requests`, etc.

**Properties**:

| Property | Type | Description |
|---|---|---|
| `.id` | `PullRequestId` | Numeric PR ID |
| `.title` | `str \| None` | PR title |
| `.status` | `str \| None` | Lifecycle status (`"active"`, `"completed"`, `"abandoned"`) |
| `.source_branch` | `str \| None` | Source ref name |
| `.target_branch` | `str \| None` | Target ref name |
| `.description` | `str \| None` | PR description body |
| `.created_by` | `str \| None` | Display name of the creator |
| `.info` | `PullRequestListItem \| PullRequestCreated` | Raw PR data |
| `.api_call` | `ApiCall` | PR-level API call |
| `.repo` | `Repository` | Parent repo - zero-cost |
| `.project` | `Project` | Parent project - zero-cost |
| `.org` | `Organization` | Parent org - zero-cost |

**Methods**:

| Method | Signature | Description |
|---|---|---|
| `.refresh(expand)` | `-> None` | Re-fetch PR info |
| `.update(*, title, description, status, is_draft)` | `-> None` | Update PR metadata |
| `.complete(last_merge_source_commit, *, completion_options)` | `-> None` | Complete (merge) the PR |
| `.abandon()` | `-> None` | Abandon the PR |
| `.restart_merge()` | `-> None` | Queue a new merge attempt to re-check conflicts (then `.refresh()`) |
| `.enable_auto_complete(identity_id?, *, completion_options)` | `-> None` | Enable auto-complete (defaults to own identity) |
| `.disable_auto_complete()` | `-> None` | Clear auto-complete |
| `.link_work_item(work_item, *, comment)` | `-> None` | Link PR to a work item via ArtifactLink |
| `.set_work_item_refs(work_item_ids)` | `(list[int]) -> None` | Set work items shown on the PR page |
| `.list_tags()` | `-> list[str]` | Label name strings |
| `.get_label_details()` | `-> list[PullRequestLabel]` | Full label objects |
| `.add_tag(name)` | `-> None` | Add a label |
| `.remove_tag(name)` | `-> None` | Remove a label |
| `.sync_labels(desired)` | `(set[str]) -> None` | Set labels to exactly *desired* |
| `.list_reviewers()` | `-> list[PullRequestReviewer]` | All reviewers |
| `.add_reviewer(reviewer_id, *, is_required, is_reapprove)` | `-> None` | Add/update a reviewer |
| `.remove_reviewer(reviewer_id)` | `-> None` | Remove a reviewer |
| `.vote(reviewer_id, vote, *, is_reapprove)` | `-> None` | Cast a vote |
| `.iter_threads()` | `-> Iterator[PullRequestThreadResponse]` | All review threads |
| `.get_thread(thread_id)` | `(int) -> PullRequestThreadResponse` | Single thread by ID |
| `.add_thread(content, *, file_path, line, status)` | `-> PullRequestThreadResponse` | Create a review thread |
| `.reply_to_thread(thread_id, content, *, parent_comment_id)` | `-> PullRequestThreadCommentResponse` | Reply to a thread |
| `.update_thread_status(thread_id, status)` | `-> PullRequestThreadResponse` | Change thread status |
| `.iter_commits()` | `-> Iterator[GitCommitRef]` | Commits in the PR |
| `.iter_work_item_ids()` | `-> Iterator[int]` | Linked work item IDs |
| `.iter_work_items()` | `-> Iterator[WorkItem]` | Linked work items (batch-fetched) |
| `.iter_iterations()` | `-> Iterator[PullRequestIterationRecord]` | Push iterations |
| `.get_iteration_changes(iteration_id)` | `(int) -> list[PrIterationChange]` | File changes for an iteration |
| `.iter_files_changed()` | `-> Iterator[PrIterationChange]` | All files changed in the PR (latest iteration) |
| `.iter_statuses()` | `-> Iterator[PullRequestStatusInfo]` | Status checks on the PR |
| `.set_status(state, context_name, *, description, iteration_id, target_url, genre)` | `-> None` | Post a status check result |

---

### `WorkItem`

Obtained via `Project.get_work_item`, `Project.iter_work_items`, `Project.create_work_item`.

**Properties**:

| Property | Type | Description |
|---|---|---|
| `.id` | `WorkItemId` | Numeric work item ID |
| `.title` | `str \| None` | `System.Title` field |
| `.state` | `str \| None` | `System.State` field |
| `.type` | `str \| None` | `System.WorkItemType` field |
| `.assigned_to` | `Any` | `System.AssignedTo` identity dict |
| `.area_path` | `str \| None` | `System.AreaPath` field |
| `.iteration_path` | `str \| None` | `System.IterationPath` field |
| `.info` | `WorkItemInfo` | Full work item data |
| `.api_call` | `ApiCall` | Work-item-level API call |
| `.project` | `Project` | Parent project - zero-cost |
| `.org` | `Organization` | Parent org - zero-cost |

**Methods**:

| Method | Signature | Description |
|---|---|---|
| `.get_field(field)` | `(str) -> Any` | Value of any field by reference name |
| `.refresh(expand)` | `-> None` | Re-fetch work item info |
| `.update(fields, *, multiline_fields_format)` | `-> None` | Update fields |
| `.move(*, iteration_path, area_path)` | `-> None` | Move to different iteration/area |
| `.delete(*, destroy=False)` | `-> None` | Soft-delete the work item; `destroy=True` removes it permanently |
| `.list_tags()` | `-> list[str]` | Tags currently set |
| `.add_tag(tag)` | `(str) -> list[str]` | Add a tag; returns updated list |
| `.remove_tag(tag)` | `(str) -> list[str]` | Remove a tag; returns updated list |
| `.iter_comments()` | `-> Iterator[WorkItemComment]` | All comments |
| `.add_comment(text, *, comment_format)` | `-> WorkItemComment` | Add a comment |
| `.update_comment(comment_id, text)` | `-> WorkItemComment` | Edit an existing comment |
| `.remove_comment(comment_id)` | `-> None` | Delete a comment |
| `.add_attachment(filename, content)` | `(str, bytes) -> WorkItemAttachmentRef` | Upload and attach a file |
| `.download_attachment(ref)` | `(WorkItemAttachmentRef) -> bytes` | Download attachment bytes |
| `.add_link(other, link_type, *, comment)` | `-> None` | Link to another work item |
| `.link_pull_request(pr, *, comment)` | `-> None` | Link to a pull request (ArtifactLink) |
| `.link_build(build, *, comment)` | `-> None` | Link to a build (ArtifactLink) |
| `.link_commit(repo, commit_id, *, comment)` | `-> None` | Link to a commit (ArtifactLink) |
| `.remove_link(relation)` | `-> None` | Remove a specific relation |
| `.iter_relations(rel_type)` | `-> Iterator[WorkItemRelation]` | All (or filtered) relations |
| `.iter_artifact_links()` | `-> Iterator[WorkItemRelation]` | Artifact links (PRs, builds, commits) |
| `.iter_attachments()` | `-> Iterator[WorkItemAttachmentRef]` | Attached file references |
| `.iter_linked_work_items(rel_type)` | `-> Iterator[WorkItem]` | Linked work items (batch-fetched) |
| `.get_parent()` | `-> WorkItem \| None` | Parent work item, or None |
| `.iter_children()` | `-> Iterator[WorkItem]` | Direct child work items |
| `.get_child_ids()` | `-> list[int]` | Child IDs from cached relations (no API call) |

---

### `Build`

Obtained via `Project.get_build`, `Project.iter_builds`, `Project.start_build`.

**Properties**:

| Property | Type | Description |
|---|---|---|
| `.id` | `int` | Numeric build ID |
| `.status` | `BuildStatus` | Current build status |
| `.number` | `str` | Build number string |
| `.result` | `BuildResult \| None` | Outcome once completed |
| `.source_branch` | `str` | Source branch ref |
| `.start_time` | `datetime \| None` | UTC start time |
| `.finish_time` | `datetime \| None` | UTC finish time |
| `.queue_time` | `datetime \| None` | UTC time when the build was queued |
| `.source_version` | `str` | Commit SHA that triggered this build |
| `.requested_by` | `str` | Display name of the identity that queued the build |
| `.requested_for` | `str \| None` | Display name of the identity the build was requested for |
| `.info` | `BuildDetails` | Full build data |
| `.api_call` | `ApiCall` | Build-level API call |
| `.pipeline` | `Pipeline` | Owning pipeline - zero-cost (cache lookup) |
| `.project` | `Project` | Parent project - zero-cost |
| `.org` | `Organization` | Parent org - zero-cost |

**Methods**:

| Method | Signature | Description |
|---|---|---|
| `.refresh()` | `-> None` | Re-fetch build info |
| `.update(status)` | `(BuildStatus) -> None` | Update build status |
| `.cancel()` | `-> None` | Request cancellation (Build API) |
| `.cancel_run()` | `-> PipelineRunInfo` | Request cancellation (Pipelines v2 API) |
| `.force_cancel()` | `-> Build` | Unstick a `cancelling` build (second cancel request completes it) |
| `.iter_previous_attempt_records(record, *, attempt=None)` / `.list_...` | `-> BuildRecordInfo` | Records of an earlier attempt of a retried record (sub-timeline) |
| `.retry()` | `-> Build` | Queue new build with same definition/branch |
| `.retry_stage(stage, *, force_all_jobs=False)` | `-> None` | Retry one stage (new record ids, `attempt=2`) |
| `.cancel_stage(stage)` | `-> None` | Cancel one stage |
| `.iter_leases()` / `.list_leases()` | `-> BuildRetentionLease` | Retention leases of the build |
| `.delete_leases(lease_ids=None)` | `-> list[int]` | Delete leases (all by default) |
| `.delete(*, remove_leases=False)` / `.deleted` | `-> None` / `bool` | Delete the build; check `deleted`, not a 404 |
| `.iter_plan_timelines()` / `.add_plan_timeline(id=None)` | `-> PlanTimelineInfo` / `UUID` | Timelines of the build's plan |
| `.iter_artifacts()` | `-> Iterator[BuildArtifact]` | Published artifacts |
| `.iter_tags()` | `-> Iterator[str]` | Tags on the build |
| `.add_tag(tag)` | `(str) -> list[str]` | Add a tag |
| `.remove_tag(tag)` | `(str) -> list[str]` | Remove a tag |
| `.get_log_text(log_id)` | `(int) -> str` | Fetch plain-text log content |
| `.iter_logs()` | `-> Iterator[BuildLogInfo]` | All log containers for the build |
| `.get_all_log_text(*, separator)` | `-> str` | Fetch and concatenate all log text |
| `.iter_timeline_records()` | `-> Iterator[BuildRecordInfo]` | Raw timeline records |
| `.find_task(predicate)` | `(Callable) -> BuildRecordInfo \| None` | First record matching predicate |
| `.iter_work_item_ids()` | `-> Iterator[int]` | Linked work item IDs |
| `.iter_work_items()` | `-> Iterator[WorkItem]` | Linked work items (batch-fetched) |
| `.iter_work_items_between(older_build, *, top)` | `-> Iterator[WorkItem]` | Work items in build range (exclusive lower bound) |
| `.iter_work_item_ids_between(older_build, *, top)` | `-> Iterator[int]` | Work item IDs in build range |
| `.iter_test_runs()` | `-> Iterator[TestRun]` | Test runs of the build (many per build possible) |
| `.iter_test_results()` | `-> Iterator[TestResult]` | Results of all runs, flat like the Tests tab |
| `.iter_code_coverage()` | `-> Iterator[CodeCoverage]` | Coverage entries the API holds (pyado writes only the entry without a pair) |
| `.iter_attachments(type)` | `(str) -> Iterator[BuildAttachmentInfo]` | Timeline attachments of one type |
| `.iter_container_items(path)` | `(str) -> Iterator[ContainerItem]` | Files in the build's file container |
| `.get_container_file(path)` | `(str) -> bytes \| None` | One container file (`None` without a container) |

### `TestRun`, `TestResult`, `CodeCoverage`

Obtained from `Build.iter_test_runs()`, `TestRun.iter_results()` and `Build.iter_code_coverage()`.

| Class | Members |
|---|---|
| `TestRun` | `.id`, `.name`, `.build`, `.is_deleted`, `.refresh()`, `.iter_results()`, `.iter_attachments()`, `.get_attachment_bytes(att)` |
| `TestResult` | `.id` (unique per run only), `.run`, `.outcome`, `.name`, `.iter_attachments()`, `.get_attachment_bytes(att)` |
| `CodeCoverage` | `.flavor`, `.platform`, `.status`, `.stats`, `.stat(label)`, `.percent(label)` |

---

### `TimelineSession` / `LogLines`

Write progress into one build's timeline from outside the pipeline (agentless
`InvokeRESTAPI` step).  See `usage.md` for a walkthrough.

```python
TimelineSession.from_tokens(*, org_name, project_id, build_id, admin_token, system_token=None)

.resolve_task(display_name) -> TimelineTarget
.find(name, *, under=None) -> TimelineTarget
.native_phase(step) -> TimelineTarget
.refresh_native() -> None   # re-read native records for the overwrite guard
.record_id(key, *, attempt=1) -> UUID

.create_job(name, *, under, key=None, attempt=1, state=..., icon=StatusIcon.COLOURED, order=None) -> TimelineTarget
.create_task(name, *, under, key=None, attempt=1, state=..., icon=StatusIcon.COLOURED, order=None) -> TimelineTarget
.set_state(target, *, state=None, result=None, percent=None) -> None
.finish(target, result=BuildRecordResult.SUCCEEDED) -> None
.report_issues(target, issues: list[BuildIssue]) -> None
.batch()                                  # one PATCH for the writes inside

.feed(step, *lines) -> None               # live only; goes to the job record
.append_log(target, text, *, create=False, wait=60.0) -> None
.attach_log(target) -> int
.complete(step, *, succeeded=True, result=None) -> None   # System token; result: JobEventResult (succeeded/failed/skipped)

LogLines().add(text) / .section(text) / .command(text) / .error(text) / .warning(text)
LogLines().group(title)                   # context manager, always closes
LogLines().lines() -> list[str];  LogLines().text() -> str
```

### `Pipeline` / `PipelineRun`

Obtained via `Project.get_pipeline`, `Project.iter_pipelines`, or `Build.pipeline`.

**`Pipeline` properties**: `.id`, `.name`, `.info`, `.api_call`, `.project`, `.org`

| Method | Signature | Description |
|---|---|---|
| `.refresh()` | `-> None` | Discard cached pipeline info |
| `.iter_runs()` | `-> Iterator[PipelineRun]` | All runs |
| `.get_run(run_id)` | `(int) -> PipelineRun` | Single run by ID |
| `.get_latest_run()` | `-> PipelineRun \| None` | Most recent run |
| `.start_run(*, resources, variables, template_parameters, stages_to_skip)` | `-> PipelineRun` | Trigger new run |
| `.preview(*, branch, template_parameters, stages_to_skip)` | `-> str` | Compile the YAML without running (final YAML) |
| `.delete()` | `-> bool` | Delete the definition (`False` if already gone) |
| `.cancel_run(run_id)` | `(int) -> PipelineRunInfo` | Cancel an in-progress run |
| `.authorize_resource(resource_type, resource_id, *, authorized)` | `-> PipelineResourcePermissions` | Grant/revoke resource access |

**`PipelineRun` properties**: `.id`, `.status`, `.result`, `.info`, `.api_call`, `.pipeline`, `.project`, `.org`

| Method | Signature | Description |
|---|---|---|
| `.refresh()` | `-> None` | Re-fetch run info |
| `.cancel()` | `-> PipelineRun` | Request cancellation |
| `.iter_approvals(state)` | `-> Iterator[PipelineApproval]` | Environment approvals for this run |

---

### `VariableGroup`

Obtained via `Project.iter_variable_groups`, `Project.get_variable_group`.

**Properties**: `.id`, `.name`, `.variables`, `.info`, `.api_call`, `.project`, `.org`

| Method | Signature | Description |
|---|---|---|
| `.refresh()` | `-> None` | Re-fetch variable group info |
| `.update(variables, *, name, description, var_group_type, provider_data)` | `-> None` | Replace all variables (and optionally metadata) |
| `.set_variable(var_name, value, *, is_secret)` | `-> None` | Set or update a single variable |
| `.unset_variable(var_name)` | `-> None` | Remove a single variable |
| `.delete()` | `-> None` | Permanently delete the variable group |

---

### `Team`

Obtained via `Project.iter_teams`, `Project.get_team`.

**Properties**: `.id`, `.name`, `.info`, `.api_call`, `.project`, `.org`

**Methods**:

| Method | Signature | Description |
|---|---|---|
| `.iter_sprint_iterations(*, timeframe_filter)` | `-> Iterator[SprintIterationInfo]` | Sprint iterations for the team |
| `.list_field_values()` | `-> list[TeamFieldValue]` | Team area-path configuration |
| `.get_field_settings()` | `-> TeamFieldSettings` | Area paths plus the default path |
| `.set_field_settings(settings)` | `(TeamFieldSettings) -> TeamFieldSettings` | Replace default and assigned area paths |
| `.add_iteration(iteration_id)` | `-> None` | Assign an iteration to the team |
| `.iter_members()` | `-> Iterator[TeamMember]` | Iterate team members |
| `.list_members()` | `-> list[TeamMember]` | All team members as a list |

---

### `Iteration` / `Area`

Obtained via `Project.get_iteration_node`, `Project.get_area_node`.

**Properties**: `.id`, `.name`, `.path`, `.info` (`ClassificationNode`), `.project`

**Methods**:

| Method | Signature | Description |
|---|---|---|
| `.iter_children()` | `-> Iterator[Iteration\|Area]` | Child nodes at next depth level |
| `.refresh(depth)` | `-> None` | Re-fetch with optional depth |

---

### `Commit`

Obtained via `Repository.iter_commits`, `Repository.get_commit`, etc.

**Properties**: `.sha` (`CommitId`), `.message`, `.author`, `.committer`, `.parents`, `.info` (`GitCommitRef`), `.repo`

---

### File change types (for `Repository.commit`)

| Class | Constructor | Description |
|---|---|---|
| `AddFile(path, content)` | `(str, str)` | Add a new file |
| `EditFile(path, content)` | `(str, str)` | Edit an existing file |
| `DeleteFile(path)` | `(str)` | Delete a file |
| `RenameFile(old_path, new_path)` | `(str, str)` | Rename/move a file |

---

## Raw Layer (`pyado.raw` / `import pyado`)

Lower-level functions - one per ADO REST endpoint. Each takes an `ApiCall` as
its first argument and returns a Pydantic model. Use when the OOP layer does
not cover an endpoint.

### `ApiCall`

```python
ApiCall(
    url: ADOUrl,
    session: requests.Session = requests.Session(),  # default: unauthenticated
    parameters: dict[str, int | str | bool] = {},
    timeout: int = 10,
)
```

| Method | Signature | Description |
|---|---|---|
| `.build_call(*args, parameters, version)` | `-> ApiCall` | Extend URL path and merge query params |
| `.get(*args, parameters, version)` | `-> Any` | HTTP GET |
| `.get_raw(*args, parameters, version)` | `-> bytes` | HTTP GET, returns raw bytes |
| `.post(*args, parameters, version, json, data)` | `-> Any` | HTTP POST |
| `.put(*args, parameters, version, json, data)` | `-> Any` | HTTP PUT |
| `.patch(*args, parameters, version, json)` | `-> Any` | HTTP PATCH |
| `.delete(*args, parameters, version)` | `-> Any` | HTTP DELETE |

**Helpers**:

```python
get_session(
    pat: str | None = None,
    bearer_token: str | None = None,
    azure_credentials: TokenCredential | None = None,
) -> requests.Session
    # Return the cached session for the given credentials.
    # Exactly one argument must be provided.

get_test_api_call() -> tuple[ApiCall, dict]
    # Build an ApiCall from src/pyado/raw/test.json (for manual testing).
```

---

### Profile / Connection

```python
get_profile_api_call(session: requests.Session) -> ApiCall
    # ApiCall for https://app.vssps.visualstudio.com/_apis

get_my_profile(profile_api_call) -> UserProfile
    # Profile of the authenticated user.

get_connection_data(org_api_call) -> ConnectionData
    # Org connection metadata including authenticated user identity.
```

---

### Projects

```python
get_project(org_api_call, name: str) -> ProjectInfo
    # Fetch a single project by name or UUID string.

iter_projects(org_api_call) -> Iterator[ProjectInfo]
    # All projects in the org (paginated).
```

---

### Repositories

```python
iter_repository_details(project_api_call) -> Iterator[RepositoryInfo]
    # All repos in the project.

get_repository_api_call(project_api_call, repository_id: UUID) -> ApiCall
    # Repo-level ApiCall.

get_repository_info(repository_api_call) -> RepositoryInfo
    # Fetch repo details.

get_repository_item_bytes(repository_api_call, path, version_descriptor_version,
                          version_descriptor_type) -> bytes | None
    # Raw file bytes at a version.

get_repository_commits(repository_api_call, search_criteria) -> list[GitCommitRef]
    # Search commits with optional criteria.

get_commit_by_id(repository_api_call, commit_id) -> GitCommitRef
    # Single commit by SHA.

get_commit_diff_page(repository_api_call, base_commit, target_commit, *,
                     skip, top) -> CommitDiffPage
    # One page of file changes between two commits.

get_repository_statistics(repository_api_call, branch) -> BranchStatistics
    # Ahead/behind counts for a branch.

iter_refs(repository_api_call, ref_filter) -> Iterator[GitRef]
    # Git refs with optional filter.

post_repository_refs(repository_api_call, ref_updates: list[GitRefUpdate]) -> None
    # Create/update/delete branches or tags.

post_push(repository_api_call, request: GitPushRequest) -> GitPushResult
    # Push one or more commits.

make_ref_update(branch, old_commit) -> GitPushRefUpdate
    # Build a ref-update entry; adds refs/heads/ prefix automatically.

make_git_acl_token(project_id, repo_id, branch) -> str
    # Build a git ACL token for the security API.

get_git_acl(org_api_call, project_id, repo_id) -> list[AccessControlList]
    # ACLs for a repository or all repos in a project.
```

---

### Pull Requests

```python
get_pr_api_call(project_api_call, repository_id, pr_id) -> ApiCall
    # PR-level ApiCall.

get_pr_details(pr_api_call, *, expand) -> PullRequestCreated
    # Full PR details.

iter_prs(project_api_call, search_criteria, *, expand) -> Iterator[PullRequestListItem]
    # PRs matching criteria (paginated).

post_pull_request(repository_api_call, request: PullRequestCreateRequest) -> PullRequestCreated
    # Create a new PR.

patch_pr(pr_api_call, update: PullRequestUpdateRequest) -> PullRequestCreated
    # Update PR fields.

post_pr_status(pr_api_call, request: PullRequestStatusRequest) -> None
    # Post a status item.

iter_pr_statuses(pr_api_call) -> Iterator[PullRequestStatusInfo]
    # Status items on the PR.

iter_pr_threads(pr_api_call) -> Iterator[PullRequestThreadResponse]
    # Review threads.

get_pr_thread(pr_api_call, thread_id) -> PullRequestThreadResponse
    # Single thread by ID.

post_pr_new_thread(pr_api_call, request: PullRequestThreadRequest) -> PullRequestThreadResponse
    # Create a review thread.

post_pr_thread_comment(pr_api_call, thread_id, comment) -> PullRequestThreadCommentResponse
    # Reply to a thread.

patch_pr_thread(pr_api_call, thread_id, status) -> PullRequestThreadResponse
    # Update thread status.

get_pr_labels_details(pr_api_call) -> list[PullRequestLabel]
    # All labels.

post_pr_label(pr_api_call, label_name) -> None
    # Add a label.

delete_pr_label(pr_api_call, label_name) -> None
    # Remove a label.

get_pr_reviewers(pr_api_call) -> list[PullRequestReviewer]
    # All reviewers.

put_pr_reviewer(pr_api_call, reviewer_id, request: PullRequestReviewerRequest) -> None
    # Add/update a reviewer.

put_pr_reviewer_vote(pr_api_call, reviewer_id, request: PullRequestReviewerVoteRequest) -> None
    # Set reviewer vote.

delete_pr_reviewer(pr_api_call, reviewer_id) -> None
    # Remove a reviewer.

iter_pr_commits(pr_api_call) -> Iterator[GitCommitRef]
    # Commits in the PR.

iter_pr_work_item_ids(pr_api_call) -> Iterator[WorkItemRef]
    # Linked work items.

iter_pr_iterations(pr_api_call) -> Iterator[PullRequestIterationRecord]
    # Push iterations.

get_pr_iteration_changes(pr_api_call, iteration_id) -> list[PrIterationChange]
    # File changes for an iteration.
```

---

### Work Items

```python
get_work_item_api_call(project_api_call, work_item_id) -> ApiCall
    # Work-item-level ApiCall.

get_work_item(work_item_api_call, *, expand) -> WorkItemInfo
    # Fetch a single work item.

post_work_items_batch(project_api_call, request: WorkItemsBatchRequest) -> list[WorkItemInfo]
    # Batch-fetch up to 200 work items.

post_work_item(project_api_call, ticket_type, json_patches) -> WorkItemInfo
    # Create a work item (JSON Patch operations).

patch_work_item(work_item_api_call, json_patches) -> WorkItemInfo
    # Update a work item (JSON Patch operations).

delete_work_item(work_item_api_call) -> None
    # Soft-delete a work item.

post_wiql(project_api_call, query: str) -> list[WorkItemRef]
    # Execute WIQL query; returns work item refs.

iter_work_item_comments(work_item_api_call) -> Iterator[WorkItemComment]
    # All comments (paginated via continuation token).

post_work_item_comment(work_item_api_call, text, *, comment_format) -> WorkItemComment
    # Add a comment.

patch_work_item_comment(work_item_api_call, comment_id, text) -> WorkItemComment
    # Edit a comment.

delete_work_item_comment(work_item_api_call, comment_id) -> None
    # Delete a comment.

post_work_item_attachment_upload(project_api_call, filename, content) -> WorkItemAttachmentRef
    # Upload a file attachment.

get_classification_node(project_call, path, *, node_type, depth) -> ClassificationNode
    # Iteration or area classification tree node.

create_classification_node(project_call, request, parent_path, *, node_type) -> str
    # Create a classification node; returns GUID.

patch_classification_node(project_call, path, request, *, node_type) -> ClassificationNode
    # Rename or update dates of a classification node.

iter_sprint_iterations(team_api_call, timeframe_filter) -> Iterator[SprintIterationInfo]
    # Sprint iterations for a team.

post_team_iteration(team_call, iteration_id) -> SprintIterationInfo
    # Assign an iteration to a team.

get_team_field_values(team_call) -> list[TeamFieldValue]
    # Team area-path configuration.

get_team_field_settings(team_call) -> TeamFieldSettings
    # Area paths plus the default area path.

patch_team_field_values(team_call, settings) -> TeamFieldSettings
    # Replace the default and assigned area paths.

get_query_tree(project_call, *, depth, expand) -> list[WorkItemQuery]
    # Root WIT query folders.

get_query_folder(project_call, folder_id, *, depth, expand) -> WorkItemQuery
    # Specific WIT query folder by GUID.
```

---

### Builds

```python
get_build_api_call(project_api_call, build_id) -> ApiCall
    # Build-level ApiCall.

get_build_details(build_api_call) -> BuildDetails
    # Full build details.

iter_builds(project_api_call, search_criteria) -> Iterator[BuildDetails]
    # Builds matching criteria.

post_build(project_api_call, request: BuildQueueRequest) -> BuildDetails
    # Queue a new build.

patch_build(build_api_call, status: BuildStatus) -> BuildDetails
    # Update build status.

get_build_log(build_api_call, log_id) -> str
    # Plain-text content of a build log.

iter_build_artifacts(build_api_call) -> Iterator[BuildArtifact]
    # Artifacts published by the build.

iter_build_tags(build_api_call) -> Iterator[str]
    # Tags on the build.

put_build_tag(build_api_call, tag) -> list[str]     # PUT; was post_build_tag
    # Add a tag.

delete_build_tag(build_api_call, tag) -> list[str]
    # Remove a tag.

iter_timeline_records(build_api_call) -> Iterator[BuildRecordInfo]
    # Timeline records (stages, jobs, tasks).

iter_build_work_item_ids(build_api_call) -> Iterator[WorkItemRef]
    # Work items linked to the build.

iter_work_items_between_builds(project_api_call, from_build_id, to_build_id,
                               *, top) -> Iterator[WorkItemRef]
    # Work items in build range (from_build_id exclusive, to_build_id inclusive).

iter_pipeline_definitions(project_api_call, *, name_filter) -> Iterator[PipelineDefinitionInfo]
    # Classic build pipeline definitions.
```

---

### Pipelines v2

```python
iter_pipelines(project_api_call, *, order_by) -> Iterator[PipelineInfo]
    # All Pipelines v2 definitions.

get_pipeline(project_api_call, pipeline_id, *, pipeline_version) -> PipelineInfo
    # Single pipeline definition.

post_pipeline_preview(project_api_call, pipeline_id, request=None) -> PipelinePreviewInfo
    # Compile the YAML without running it (previewRun); .final_yaml.
    # Pick the branch with PipelineRunRequest(resources=make_run_resources("main")).

get_build_definition(project_api_call, definition_id) -> PipelineDefinitionInfo
post_build_definition(project_api_call, BuildDefinitionCreateRequest) -> PipelineDefinitionInfo
    # Create a YAML definition (process.type=2).
delete_build_definition(project_api_call, definition_id) -> bool
    # False when already gone (404).  Never under a running build.

iter_build_leases(build_api_call) / list_build_leases(...) -> BuildRetentionLease
delete_build_leases(project_api_call, lease_ids) -> None
delete_build(build_api_call) -> None
    # 400 TF900561 while leases exist, 403 while running; check BuildDetails.deleted.
patch_build_stage(build_api_call, stage_ref_name, BuildStageState, *, force_retry_all_jobs=None)
    # Retry or cancel one stage.

iter_pipeline_runs(project_api_call, pipeline_id) -> Iterator[PipelineRunInfo]
    # All runs of a pipeline.

get_pipeline_run(project_api_call, pipeline_id, run_id) -> PipelineRunInfo
    # Single pipeline run.

post_pipeline_run(project_api_call, pipeline_id, request) -> PipelineRunInfo
    # Trigger a new pipeline run.

post_pipeline_permission(project_api_call, resource_type, resource_id,
                         pipeline_id, *, authorized) -> PipelineResourcePermissions
    # Authorize/de-authorize a resource for a pipeline (additive only).
```

---

### Distributed Task / Active Task

```python
get_plan_api_call(project_api_call, hub_name, plan_id) -> ApiCall
get_timeline_api_call(project_api_call, hub_name, plan_id, timeline_id) -> ApiCall
get_job_api_call(project_api_call, hub_name, plan_id, timeline_id, job_id) -> ApiCall
get_log_api_call(project_api_call, hub_name, plan_id, log_id) -> ApiCall

post_job_feed(job_api_call, payload: JobFeedPayload) -> None
    # Append messages to the task timeline feed.

post_job_logs(log_api_call, message: str) -> None
    # Append a log message to the task log.

post_job_event(plan_api_call, payload: JobEventPayload) -> None
    # Notify ADO that the task has completed.

patch_timeline_records(timeline_api_call, payload: TimelineRecordsUpdatePayload) -> None
    # Update timeline records.

post_environment(project_api_call, EnvironmentRequest) -> EnvironmentInfo
    # Create a pipeline environment (authorise pipelines via patch_pipeline_permission).

delete_environment(project_api_call, environment_id) -> None
    # Delete a pipeline environment.

delete_work_item(work_item_api_call, *, destroy=False) -> None
    # Soft-delete a work item; destroy=True deletes it permanently.

iter_approvals(project_api_call, state) -> Iterator[PipelineApproval]
    # Pipeline environment approvals.

patch_approvals(project_api_call, updates: list[PipelineApprovalUpdateRequest]) -> None
    # Patch one or more approvals.
```

---

### Test Plans / Releases / Audit

```python
iter_test_plans(project_api_call, *, owner, active_only) -> Iterator[TestPlanInfo]   # list_test_plans
get_test_plan(project_api_call, plan_id) -> TestPlanInfo
iter_test_suites(project_api_call, plan_id, *, as_tree) -> Iterator[TestSuiteInfo]   # list_test_suites
iter_test_cases(project_api_call, plan_id, suite_id) -> Iterator[TestCaseInfo]       # list_test_cases
iter_project_test_runs(project_api_call, *, top, state) -> Iterator[TestRunInfo]     # list_project_test_runs

# Test plan WRITES need the Test Plans licence; not covered by the live test suite
# (the test organisation has none, HTTP 403), unit-tested against mocks only.
post_test_plan(project_api_call, TestPlanCreateRequest) -> TestPlanInfo
delete_test_plan(project_api_call, plan_id) -> None
post_test_suite(project_api_call, plan_id, TestSuiteCreateRequest) -> TestSuiteInfo
delete_test_suite(project_api_call, plan_id, suite_id) -> None
post_test_cases(project_api_call, plan_id, suite_id, [TestCaseAddRequest]) -> list[TestCaseInfo]
delete_test_case(project_api_call, work_item_id) -> None   # DELETE test/testcases/{id}

# vsrm.dev.azure.com (host switched via ApiCall.with_host)
iter_releases(project_api_call, *, definition_id, status, top) -> Iterator[ReleaseInfo]  # list_releases
get_release(project_api_call, release_id) -> ReleaseInfo
post_release(project_api_call, ReleaseStartRequest) -> ReleaseInfo
patch_release_environment(project_api_call, release_id, env_id, ReleaseEnvironmentUpdate) -> ReleaseEnvironmentInfo
iter_release_definitions(project_api_call, *, search_text, top) -> Iterator[ReleaseDefinitionInfo]

# auditservice.dev.azure.com, org-level call
iter_audit_log(org_api_call, *, start_time, end_time, batch_size, skip_aggregation) -> Iterator[AuditLogEntry]
iter_audit_streams(org_api_call) -> Iterator[AuditStreamInfo]   # list_audit_log / list_audit_streams
post_audit_stream(org_api_call, AuditStreamCreateRequest, *, days_to_backfill=0) -> AuditStreamInfo
    # needs a real Splunk / Event Hubs / Log Analytics target: not covered by the live test suite
```

---

### Variable Groups

```python
get_variable_group_api_call(project_api_call, var_group_id) -> ApiCall
    # Variable-group-level ApiCall.

iter_variable_group_details(project_api_call) -> Iterator[VariableGroupInfo]
    # All variable groups in the project.

get_variable_group_details(variable_group_api_call) -> VariableGroupInfo
    # Single variable group.

put_variable_group(variable_group_api_call, request: VariableGroupUpdateRequest) -> VariableGroupInfo
    # Replace a variable group's content.

post_variable_group(project_api_call, request: VariableGroupCreateRequest) -> VariableGroupInfo
    # Create a new variable group.

delete_variable_group(variable_group_api_call) -> None
    # Permanently delete a variable group.
```

---

### Teams

```python
iter_teams(org_api_call, project_name: str) -> Iterator[TeamInfo]
    # All teams in a project.

get_team(org_api_call, project_name, team_name_or_id) -> TeamInfo
    # Single team by name or UUID.
```

---

### Identity / Graph

```python
get_vssps_api_call(session: requests.Session, org_name) -> ApiCall
    # ApiCall for https://vssps.dev.azure.com/{org}.

get_identities(vssps_call, descriptors: list[str]) -> list[IdentityInfo]
    # Resolve subject descriptors to identity records.

iter_graph_groups(vssps_call) -> Iterator[GraphGroup]
    # All graph groups in the org.
```

---

## Key Enums and Types

| Name | Module | Description |
|---|---|---|
| `WorkItemFieldName` | `raw` | Well-known field reference names (`TITLE`, `STATE`, etc.) |
| `WorkItemState` | `raw` | Standard work item state values |
| `WorkItemType` | `raw` | Standard work item type names |
| `WorkItemRelationType` | `raw` | Relation type strings (`PARENT`, `CHILD`, `ARTIFACT_LINK`, etc.) |
| `WorkItemArtifactUrlPrefix` | `raw` | `vstfs:///` URL prefixes for artifact links |
| `WorkItemExpand` | `raw` | Expand options: `NONE`, `RELATIONS`, `FIELDS`, `LINKS`, `ALL` |
| `BuildStatus` | `raw` | `ALL`, `COMPLETED`, `IN_PROGRESS`, `NOT_STARTED`, etc. |
| `BuildResult` | `raw` | `SUCCEEDED`, `FAILED`, `CANCELED`, `PARTIALLY_SUCCEEDED` |
| `PullRequestStatus` | `raw` | `ACTIVE`, `ABANDONED`, `COMPLETED` |
| `PullRequestVote` | `raw` | `APPROVED` (10), `NO_VOTE` (0), `REJECTED` (-10), etc. |
| `PullRequestThreadStatus` | `raw` | `ACTIVE`, `FIXED`, `CLOSED`, `WONT_FIX`, etc. |
| `PullRequestStatusState` | `raw` | `SUCCEEDED`, `FAILED`, `PENDING`, `ERROR`, etc. |
| `GitPullRequestMergeStrategy` | `raw` | `NO_FAST_FORWARD`, `SQUASH`, `REBASE`, `REBASE_MERGE` |
| `PipelineRunState` | `raw` | `IN_PROGRESS`, `COMPLETED`, `CANCELING`, `UNKNOWN` |
| `PipelineRunResult` | `raw` | `SUCCEEDED`, `FAILED`, `CANCELED`, `UNKNOWN` |
| `PipelineApprovalStatus` | `raw` | `APPROVED`, `REJECTED`, `PENDING`, `CANCELED`, etc. |
| `PipelineResourceType` | `raw` | `ENDPOINT`, `ENVIRONMENT`, `QUEUE`, `VARIABLE_GROUP`, etc. |
| `ClassificationNodeUrlType` | `raw` | `ITERATIONS`, `AREAS` |
| `SprintIterationTimeframe` | `raw` | `PAST`, `CURRENT`, `FUTURE` |
| `GitChangeType` | `raw` | `ADD`, `EDIT`, `DELETE`, `RENAME` |
| `GitStatusState` | `raw` | `SUCCEEDED`, `FAILED`, `PENDING`, `ERROR`, etc. |
| `VersionDescriptorType` | `raw` | `BRANCH`, `TAG`, `COMMIT`, `TIP` |
| `TextFormat` | `raw` | `HTML`, `MARKDOWN` (for work item comments) |
| `WorkItemQueryExpand` | `raw` | `NONE`, `MINIMAL`, `CLAUSES`, `ALL` |
| `ZERO_SHA` | `raw` | All-zeros SHA; use as `old_object_id` for a new branch |
| `GIT_SECURITY_NAMESPACE_ID` | `raw` | Security namespace GUID for git ACL lookups |
