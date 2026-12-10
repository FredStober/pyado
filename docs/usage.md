# Usage Guide

This guide covers every part of the pyado public API. It is organised by domain.
Each section explains what the functions do and why you would use them before
showing the code.

**See also:**
[API reference](reference.md) ·
[Quick reference](quick_reference.md) ·
[Alternatives](alternatives.md) ·
[Contributor guide](contributing.md)

> **Why not the official `azure-devops` package?**
> Microsoft's auto-generated client surfaces models typed as `object`, omits
> pagination handling on many endpoints, and requires a separate
> `azure-identity` or `azure-devops` connection object for authentication.
> pyado replaces all of that with one `ApiCall` model, Pydantic-validated inputs
> and outputs on every function, and transparent pagination built into every
> iterator. See the [alternatives comparison](alternatives.md) for a full
> side-by-side overview.

**Contents:**
[Quick start](#quick-start) ·
[OOP interface](#oop-interface) ·
[ApiCall](#the-apicall-object) ·
[Work items](#work-items) ·
[Pull requests](#pull-requests) ·
[Repository](#repository) ·
[Git push](#git-push) ·
[Builds](#builds) ·
[Pipeline task callbacks](#pipeline-task-callbacks) ·
[Pipeline runs (YAML)](#pipeline-runs-yaml-pipelines) ·
[Projects](#projects) ·
[Variable groups](#variable-groups) ·
[Profile](#profile) ·
[Search](#search) ·
[Environments](#environments) ·
[Agents and queues](#agents-and-queues) ·
[Secure files](#secure-files) ·
[Service endpoints](#service-endpoints) ·
[Task groups](#task-groups) ·
[Service hooks](#service-hooks) ·
[Wikis](#wikis) ·
[Dashboards](#dashboards) ·
[Notifications](#notification-subscriptions) ·
[Security namespaces and ACLs](#security-namespaces-and-acls) ·
[Group membership](#group-membership-vssps-graph) ·
[Classification nodes](#classification-nodes-areas-and-iterations---raw-api) ·
[Board configuration](#board-configuration---raw-api) ·
[Team settings](#team-settings---raw-api) ·
[Policy configuration](#policy-configuration---raw-api) ·
[Process info](#process-info) ·
[Process templates](#process-templates)

---

## Quick start

Install pyado and run the five most common operations in under a minute.

```console
$ pip install pyado
```

Set your credentials in the environment - every ADO personal access token
(PAT) works:

```console
$ export AZURE_DEVOPS_ORG=https://dev.azure.com/myorg
$ export AZURE_DEVOPS_EXT_PAT=<your-pat>
```

```python
import pyado

svc = pyado.AzureDevOpsService()  # reads env vars
proj = svc.org.get_project("MyProject")

# 1. Read a work item
wi = proj.boards.get_work_item(42)
print(wi.title, wi.state)

# 2. Update a work item
wi.update({"System.State": "Resolved"})

# 3. List active pull requests
for pr in proj.repos.iter_active_prs():
    print(pr.repo.name, pr.title, pr.status)

# 4. Queue a build
pipeline = proj.pipelines.get_pipeline("deploy-prod")
build = proj.pipelines.start_build(pipeline)
print(build.id, build.number)

# 5. Read a file from a repository
repo = proj.repos.get_repository("backend")
content = repo.get_file_by_branch("/pyproject.toml", "main")
print(content[:200])
```

All five examples above work identically in CI/CD pipelines - the
`SYSTEM_TEAMFOUNDATIONCOLLECTIONURI` and `SYSTEM_ACCESSTOKEN` variables that
ADO injects into agent jobs are recognised automatically.

The `System.AccessToken` is only valid for a limited time: the job's
`timeoutInMinutes` plus 15 minutes after the job started (about 75 minutes with
the default timeout).  After that every call returns HTTP 401.  It is also the
only credential that can send `TaskCompleted` for an agentless step; see
`docs/AGENT.md`, quirks 17-19.

---

## OOP interface

The OOP layer (`pyado.oop`, re-exported from the top-level `pyado` package)
wraps every ADO resource as a Python object. Instead of constructing `ApiCall`
objects yourself, you navigate a hierarchy:

```text
AzureDevOpsService
└── Organization
    ├── agent pools, graph groups/users, user entitlements
    ├── hook subscriptions + publishers
    ├── work process templates  → Process  (WITs, states, fields, rules, behaviors)
    └── Project
        ├── .repos       → ProjectRepos   (repositories, pull requests, branches, tags)
        ├── .boards      → ProjectBoards  (work items, iterations, areas, teams)
        ├── .pipelines   → ProjectPipelines (builds, runs, approvals, environments,
        │                                    agent queues, service endpoints,
        │                                    task groups)
        │   └── .library → PipelineLibrary (variable groups, secure files)
        ├── .search      → ProjectSearch  (code, work item, wiki, package search)
        └── .settings    → ProjectSettings (policies, process info)
```

Back-navigation (`build.project`, `pr.repo.org`, etc.) is always zero-cost.

Objects obtained from different factory paths share identity when they
represent the same ADO resource: `build.project is wi.project` is guaranteed.

Enum types and Pydantic models used as arguments to OOP methods come from
`pyado.raw`:

```python
from pyado.raw import (
    PullRequestVote,
    PullRequestStatusState,
    PullRequestStatusContext,
    PullRequestThreadStatus,
    WorkItemRelationType,
    PipelineResourceType,
    SprintIterationTimeframe,
    VariableInfo,
)
```

### Authentication and construction

```python
import pyado

# Explicit credentials
svc = pyado.AzureDevOpsService(
    org="https://dev.azure.com/myorg",
    pat="<personal-access-token>",
)

# From environment variables (AZURE_DEVOPS_ORG or SYSTEM_TEAMFOUNDATIONCOLLECTIONURI,
# plus AZURE_DEVOPS_EXT_PAT)
svc = pyado.AzureDevOpsService()

# Azure identity / managed identity (any azure-identity TokenCredential)
from azure.identity import DefaultAzureCredential

svc = pyado.AzureDevOpsService(
    org="https://dev.azure.com/myorg",
    azure_credentials=DefaultAzureCredential(),
)

# Navigate to a project
org = svc.org
proj = org.get_project("MyProject")
```

### Organization

```python
org = svc.org

# List all projects
for project in org.iter_projects():
    print(project.name, project.id)

# Connection metadata (confirms auth, returns org info)
data = org.get_connection_data()
print(data.authenticated_user.provider_display_name)

# Authenticated user's profile
me = org.get_my_profile()
print(me.display_name, me.email_address)

# Identity lookups
groups = list(org.iter_graph_groups())
identities = org.get_identities([g.descriptor for g in groups[:3]])

# Agent pools (org-scoped)
for pool in org.iter_agent_pools():
    print(pool.name, pool.is_hosted)
    for agent in pool.iter_agents():
        print(f"  {agent.name}  {agent.status}")
    pool.list_agents()  # list variant

pools = org.list_agent_pools()  # list variant
pool = org.get_agent_pool("Default")

# Org-wide search
from pyado.raw import CodeSearchRequest, SearchRequest

for result in org.search.search_code(CodeSearchRequest(search_text="ApiCall", top=10)):
    print(result.file_name, result.path)

for result in org.search.search_work_items(
    SearchRequest(search_text="memory leak", top=5)
):
    print(result.id, result.fields.get("System.Title"))

# Notification subscriptions
for sub in org.iter_notification_subscriptions():
    print(sub.id, sub.description)

# Service hooks
for sub in org.iter_hook_subscriptions():
    print(sub.id, sub.publisher_id, sub.event_type)

for publisher in org.iter_hook_publishers():
    print(publisher.id, publisher.name)

# Work process templates
for process in org.iter_processes():
    print(process.id, process.name)
process = org.get_process(process_uuid)
```

### Project

```python
proj = org.get_project("MyProject")
print(proj.name, proj.id)

# Force a fresh fetch
proj.refresh()

# Access the owning org - zero API calls
assert proj.org is org

# Section objects - the main entry points for all sub-resources
proj.repos  # ProjectRepos   - repositories, pull requests, branches, tags
proj.boards  # ProjectBoards  - work items, iterations, areas, teams
proj.pipelines  # ProjectPipelines - builds, runs, approvals, environments, library
proj.search  # ProjectSearch  - code, work item, wiki, package search
proj.settings  # ProjectSettings - policies, process info
proj.pipelines.library  # PipelineLibrary - variable groups, secure files

# Teams (convenience - delegates to proj.boards)
for team in proj.iter_teams():
    print(team.name)
default_team = proj.get_default_team()

# Wikis
for wiki in proj.iter_wikis():
    print(wiki.name, wiki.type)
    pages = wiki.list_pages(recursion_level=2)

# Dashboards
for dashboard in proj.iter_dashboards():  # all teams
    print(dashboard.name, dashboard.team.name)
for dashboard in proj.iter_dashboards(team):  # one team
    print(dashboard.name)
dashboard = proj.get_dashboard(dashboard_id)
```

### Repository

```python
repo = proj.repos.get_repository("myrepo")  # by name
repo = proj.repos.get_repository_by_id(repo_uuid)  # by UUID
print(repo.name, repo.default_branch, repo.web_url)

# List all repos
for repo in proj.repos.iter_repositories():
    print(repo.name)

# File content
text = repo.get_file_by_branch("/config.json", "main")
text = repo.get_file_by_commit("/config.json", "abc123")
raw_bytes = repo.get_file_bytes_by_branch("/image.png", "main")

# Git refs
for ref in repo.iter_refs(name_filter="heads/release/"):
    print(ref.name, ref.object_id)

# Branch management
repo.create_branch("feature/new-branch", from_commit="abc123")
repo.delete_branch("feature/old-branch", current_commit="def456")

# Single-file commit helpers
repo.commit_file_delete("main", "/old_config.json", "chore: remove old config")
repo.commit_file_rename("main", "/a.json", "/b.json", "refactor: rename config")

# Ahead/behind statistics
stats = repo.get_statistics("feature/my-branch")
print(stats.ahead_count, stats.behind_count)

# Commits
for commit in repo.iter_commits(branch="main", top=10):
    print(commit.id, commit.message)
commit = repo.get_commit("abc123")

# Diff between two commits
for change in repo.iter_commit_diff("abc123", "def456"):
    print(change.change_type, change.item.path)

# Ancestry check - is "abc123" reachable from "def456"?
if repo.is_ancestor("abc123", "def456"):
    print("def456 descends from abc123")

# ACL
acl = repo.list_acl()
```

### Tag

```python
# List tags in a repository
for ref in repo.iter_git_tags():  # yields GitRef
    print(ref.name, ref.object_id)

# List tags as Tag objects (project-level convenience)
for tag in proj.repos.iter_git_tags("myrepo"):
    print(tag.name, tag.full_name, tag.commit_id)
tags = proj.repos.list_git_tags("myrepo")  # list variant

# Create a lightweight tag
repo.create_git_tag("v1.2.3", "abc123")

# Delete a tag
repo.delete_git_tag("v1.2.3", "abc123")  # requires current commit SHA

# Work with Tag objects
tag = next(proj.repos.iter_git_tags("myrepo"))
commit = tag.get_commit()  # resolves annotated tags automatically
info = tag.get_annotated_info()  # None for lightweight tags
tag.delete()  # removes the tag from the repo
```

### Committing files

```python
from pyado import AddFile, EditFile, DeleteFile, RenameFile

# Push a single commit (fetches current HEAD automatically)
result = repo.commit(
    "main",
    "chore: update config",
    [
        EditFile("/config.json", '{"key": "value"}'),
        DeleteFile("/old_config.json"),
        AddFile("/new_file.txt", "hello"),
        RenameFile("/a.json", "/b.json"),
    ],
)
print(result.commits[0].commit_id)

# Advanced: build ref updates and commits manually
ref_update = pyado.make_ref_update("main", current_head_sha)
commit = pyado.GitPushCommit(
    comment="msg", changes=[...]
)  # see "Pushing multiple changes"
result = repo.push_commits([ref_update], [commit])
```

### Pull Request

```python
# Create
pr = repo.create_pull_request(
    title="Update config",
    source_branch="feature/update-config",
    target_branch="main",
    description="Fixes #123.",
)

# Fetch existing
pr = repo.get_pull_request(42)

# List
for pr in repo.iter_pull_requests():  # active by default
    print(pr.id, pr.title, pr.status)

for pr in proj.repos.iter_active_prs():  # across all repos in the project
    print(pr.repo.name, pr.title)

# Find PR by source branch
pr = repo.get_pr_for_branch("feature/my-branch")  # None if not found

# Properties (no API call)
print(pr.id, pr.title, pr.status, pr.source_branch, pr.target_branch)
print(pr.created_by, pr.description)

# Re-fetch
pr.refresh()

# Back-navigation - zero API calls
assert pr.repo is repo
assert pr.project is proj

# Labels
pr.add_tag("ready-to-merge")
pr.remove_tag("do-not-merge")
labels = pr.list_tags()

# Reviewers
pr.add_reviewer("<identity-id>", is_required=True)
pr.remove_reviewer("<identity-id>")
pr.vote("<identity-id>", PullRequestVote.APPROVED)
reviewers = pr.list_reviewers()

# Threads (review comments)
thread = pr.add_thread(
    "This import is unused.",
    file_path="/src/foo.py",
    line=42,
)
pr.reply_to_thread(thread.id, "Fixed in the latest push.")
pr.update_thread_status(thread.id, PullRequestThreadStatus.FIXED)
thread = pr.get_thread(thread.id)  # fetch a single thread by ID
for thread in pr.iter_threads():
    print(thread.status, thread.comments[0].content)

# Work item association
pr.link_work_item(wi)  # artifact link on the work item
pr.set_work_item_refs([wi.id])  # visible in the ADO PR page
for wi_id in pr.iter_work_item_ids():
    print(wi_id)

# Status checks
pr.set_status(
    PullRequestStatusState.SUCCEEDED,
    "ci/integration-tests",
    description="All 142 tests passed",
)
for status in pr.iter_statuses():
    print(status.context.name, status.state)

# Commits and iterations
for commit in pr.iter_commits():
    print(commit.commit_id, commit.comment)
for iteration in pr.iter_iterations():
    changes = pr.get_iteration_changes(iteration.id)

# Lifecycle
pr.update(title="New title", is_draft=False)
pr.enable_auto_complete()  # uses own identity automatically
pr.enable_auto_complete("<identity-id>")  # or pass an explicit identity
pr.disable_auto_complete()
pr.complete(last_merge_source_commit="<sha>")
pr.abandon()

# Re-check merge conflicts: queue a new merge attempt, then refresh later
pr.restart_merge()
time.sleep(10)
pr.refresh()
print(pr.info.merge_status)  # "succeeded" | "conflicts"
```

### WorkItem

```python
wi = proj.boards.get_work_item(153)

# Properties (no API call after construction)
print(wi.id, wi.title, wi.state, wi.type)
print(wi.area_path, wi.iteration_path, wi.assigned_to)
print(wi.get_field("Microsoft.VSTS.Common.Priority"))

# Iterate by WIQL
for wi in proj.boards.iter_work_items(
    "SELECT [System.Id] FROM WorkItems WHERE [System.State] = 'Active'"
):
    print(wi.title)

# Batch fetch (efficient when you have IDs already)
items = proj.boards.list_work_items_by_ids([123, 456, 789])

# Create
wi = proj.boards.create_work_item(
    "Task",
    fields={
        "System.Title": "Investigate memory leak",
        "System.AssignedTo": "jane@example.com",
    },
)

# Update
wi.update({"System.State": "Resolved"})
wi.update(
    {"System.Description": "## Fix\nSee PR #42."},
    multiline_fields_format={"System.Description": "markdown"},
)
wi.refresh()

# Tags
wi.add_tag("reviewed")
wi.remove_tag("needs-work")
tags = wi.list_tags()

# Comments
comment = wi.add_comment("Confirmed in staging.", comment_format="markdown")
wi.update_comment(comment.id, "Confirmed - closing.")
wi.remove_comment(comment.id)
for comment in wi.iter_comments():
    print(comment.created_by.display_name, comment.text)

# Attachments
ref = wi.add_attachment("report.html", open("report.html", "rb").read())
print(ref.url)

# Links between work items
parent = wi.get_parent()
for child in wi.iter_children():
    print(child.title)
wi.add_link(other_wi, WorkItemRelationType.CHILD)
for rel in wi.iter_relations():
    print(rel.rel, rel.url)
wi.remove_link(rel)  # remove by matching rel + url

# Artifact links
wi.link_pull_request(pr)
wi.link_build(build)
wi.link_commit(repo, "abc123")

# Move to a different iteration or area
wi.move(iteration_path="MyProject\\Sprint 42")
wi.move(area_path="MyProject\\Team A")
wi.move(iteration_path="MyProject\\Sprint 42", area_path="MyProject\\Team A")

# Delete (soft - restorable from Recycle Bin for 30 days)
wi.delete()

# Destroy permanently (skips the Recycle Bin; cannot be undone)
wi.delete(destroy=True)
```

### Build

```python
build = proj.pipelines.get_build(456)

# Properties
print(build.id, build.number, build.status, build.result)
print(build.source_branch, build.source_version)
print(build.start_time, build.finish_time, build.queue_time)
print(build.requested_by, build.requested_for)

# Pipeline definition back-reference - zero API calls
print(build.pipeline.name)

# Pipeline run back-reference (Pipelines v2)
run = build.pipeline_run  # PipelineRun or None

# List builds
for build in proj.pipelines.iter_builds(status_filter="completed"):
    print(build.id, build.result)

# Latest build for a pipeline
pipeline = proj.pipelines.get_pipeline("deploy-prod")
latest = proj.pipelines.get_latest_build(pipeline)

# Queue a new build
build = proj.pipelines.start_build(
    pipeline,
    source_branch="refs/heads/main",
    parameters={"env": "staging"},
)

# Retry with the same definition and branch
new_build = build.retry()

# Re-fetch
build.refresh()

# Lifecycle
build.cancel()
build.cancel_run()  # cancel via Pipelines v2; returns PipelineRunInfo
# A build stuck in "cancelling" (agent gone) completes when the cancel request
# is sent a second time; force_cancel() re-reads the build and sends it again.
build.force_cancel()

# Records of an EARLIER attempt of a retried stage/job live in a sub-timeline
# (they are no longer in the root timeline); follow previous_attempts:
retried = build.find_task(lambda r: bool(r.previous_attempts))
if retried is not None:
    old_records = build.list_previous_attempt_records(retried)  # latest earlier
    first_try = build.list_previous_attempt_records(retried, attempt=1)

# Retry or cancel ONE stage (the stage and its dependents get new record
# ids and attempt=2; build.retry() above queues a whole new build instead)
build.retry_stage("deploy", force_all_jobs=True)
build.cancel_stage("deploy")

# Retention leases and deleting a build.  A *successful* run holds two
# leases (failed or canceled runs none); ADO refuses to delete a build while
# leases exist (HTTP 400 TF900561) or while it runs (HTTP 403).  Only remove
# leases of builds you own.
for lease in build.iter_leases():
    print(lease.lease_id, lease.owner_id)
build.delete(remove_leases=True)
assert build.deleted  # a deleted build still answers GET with deleted=true

# Plan timelines: the root timeline (id == plan id) plus extra ones, e.g. the
# one task.logdetail records go to.  Records in an extra timeline are not
# drawn in the build's tree.
for timeline in build.iter_plan_timelines():
    print(timeline.id)
new_timeline_id = build.add_plan_timeline()

# Tags
build.add_tag("release-candidate")
build.remove_tag("release-candidate")
for tag in build.iter_tags():
    print(tag)

# Artifacts
for artifact in build.iter_artifacts():
    print(artifact.name, artifact.resource.download_url)
build.download_artifact(artifact)  # returns bytes

# Pipeline environment approvals linked to this build
for approval in build.iter_approvals():
    print(approval.id, approval.status)

# Timeline records (flat; link them through parent_id)
for record in build.iter_timeline_records():
    print(record.type_name, record.name, record.result)

# Find a specific task without iterating manually
task = build.find_task(lambda t: t.name == "Publish Test Results")

# Logs
for log_info in build.iter_logs():
    print(log_info.id)
all_text = build.get_all_log_text()  # concatenates every log with "\n"
all_text = build.get_all_log_text(separator="\n---\n")

# Work items
for wi_id in build.iter_work_item_ids():
    print(wi_id)
for wi in build.list_work_items():  # returns WorkItem objects
    print(wi.title)
for wi_id in build.iter_work_item_ids_between(older_build):
    print(wi_id)
for wi in build.iter_work_items_between(older_build, top=50):
    print(wi.title)
```

To report progress of an external task into a build's timeline, see
`TimelineSession` below.

### Pipeline

```python
# Create a YAML pipeline from a file in a repository.  The queue defaults to
# the project's first agent queue (proj.pipelines.iter_agent_queues()).
pipeline = proj.pipelines.create_pipeline(
    "my-pipeline",
    repository=repo,
    yaml_path="/ci/pipeline.yml",
    branch="main",
    report_build_status=True,
)

# Compile the YAML without running it: returns the final YAML with templates
# expanded.  A template error raises AzureDevOpsBadRequestError.
final_yaml = pipeline.preview(branch="feature/x", template_parameters={"env": "dev"})

# Delete the definition (False if it was already gone).  Never delete a
# definition under a running build: the build then stays "cancelling" for
# 16-85 minutes.  Cancel it and wait for "completed" first.
pipeline.delete()

pipeline = proj.pipelines.get_pipeline("deploy-prod")  # by name
pipeline = proj.pipelines.get_pipeline_by_id(99)  # by numeric ID
print(pipeline.id, pipeline.name)

# List
for pipeline in proj.pipelines.iter_pipelines():
    print(pipeline.id, pipeline.name)

# Runs
run = pipeline.start_run(
    template_parameters={"env": "staging", "run_smoke_tests": "true"},
    stages_to_skip=["deploy-prod"],
)
run = pipeline.get_run(run_id=1)
for run in pipeline.iter_runs():
    print(run.id, run.state, run.result)
latest = pipeline.get_latest_run()

# Resource permissions
pipeline.authorize_resource(
    PipelineResourceType.VARIABLE_GROUP,
    resource_id="42",
)

# Approvals (project-level)
for approval in proj.pipelines.iter_approvals():
    print(approval.id, approval.status)
proj.pipelines.approve(approval.id, comment="LGTM")
proj.pipelines.reject(approval.id, comment="Not ready")

# Task groups
for tg in proj.pipelines.iter_task_groups():
    print(tg.id, tg.name)
tg = proj.pipelines.get_task_group("my-deploy-steps")
tg = proj.pipelines.get_task_group_by_id(task_group_uuid)
```

### VariableGroup

```python
vg = proj.pipelines.library.get_variable_group("my-group")
print(vg.id, vg.name)
for name, info in vg.variables.items():
    print(f"  {name} = {info.value!r}  (secret: {info.is_secret})")

# Iterate all groups
for vg in proj.pipelines.library.iter_variable_groups():
    print(vg.name)

# Set a single variable (read-modify-write)
vg.set_variable("MY_VAR", "new-value")
vg.set_variable("SECRET_VAR", "secret", is_secret=True)

# Delete a variable
vg.unset_variable("OLD_VAR")

# Replace the whole variable map
vg.update(
    {
        **vg.variables,
        "MY_VAR": VariableInfo(value="updated"),
    }
)
vg.refresh()

# Create a new variable group
new_vg = proj.pipelines.library.create_variable_group(
    "my-new-group",
    {"ENV": VariableInfo(value="prod")},
    description="Production settings",
)

# Permanently delete a variable group
vg.delete()
```

### Team

```python
team = proj.boards.get_team("Backend Team")
print(team.id, team.name)
for team in proj.boards.iter_teams():
    print(team.name)
default_team = proj.get_default_team()

# Sprint iterations
for sprint in team.iter_sprint_iterations():
    print(sprint.name, sprint.attributes.start_date)
for sprint in team.iter_sprint_iterations(
    timeframe_filter=SprintIterationTimeframe.CURRENT
):
    print(sprint.name)

# Area path configuration
field_values = team.list_field_values()  # list[TeamFieldValue]
settings = team.get_field_settings()  # TeamFieldSettings (incl. default path)
print(settings.default_value)
team.set_field_settings(settings)  # write it back

# Assign iteration to team (or remove it)
team.add_iteration(iteration_id)
team.remove_iteration(iteration_id)  # also available as raw.delete_team_iteration

# Members
for member in team.iter_members():
    print(member.identity.display_name)
members = team.list_members()  # returns a list

# Team dashboards
for dashboard in team.iter_dashboards():
    print(dashboard.name)
dashboard = team.get_dashboard(dashboard_id)
widgets = dashboard.widgets
```

### Iteration and Area nodes

```python
# Iteration tree
root = proj.boards.get_iteration_node(depth=2)
for child in root.children:
    print(child.name, child.start_date, child.finish_date)

# Create an iteration
new_iter = proj.boards.create_iteration(
    "Sprint 42",
    start_date=date(2025, 1, 1),
    finish_date=date(2025, 1, 14),
)
# Add iteration to a team
new_iter.add_to_team(team)
team.add_iteration(iteration_id)
proj.boards.add_team_iteration("Backend Team", iteration_id)

# Area tree
root = proj.boards.get_area_node(depth=2)
for child in root.children:
    print(child.name)

new_area = proj.boards.create_area("New Area")
```

### WIT query folders

```python
tree = proj.boards.get_query_tree(depth=2)
folder = proj.boards.get_query_folder(folder_id="<uuid>", depth=1)
```

### Work item types

```python
# All work item types in the project process
for wit in proj.boards.iter_work_item_types():
    print(wit.name, wit.reference_name, wit.color)
    for state in wit.iter_states():
        print(f"  state: {state.name}  ({state.state_category})")
    for field in wit.iter_fields():
        print(f"  field: {field.name}  ({field.field_type})")

wit = proj.boards.get_work_item_type("Task")

# Work item type categories (e.g. "Microsoft.RequirementCategory")
for cat in proj.boards.iter_work_item_type_categories():
    print(cat.name, [t.name for t in cat.work_item_types])
```

### Search

```python
from pyado.raw import CodeSearchRequest, SearchRequest

# Project-scoped code search
for result in proj.search.search_code(CodeSearchRequest(search_text="ApiCall", top=20)):
    print(result.file_name, result.path, result.repository.name)

# Project-scoped work item search
for result in proj.search.search_work_items(
    SearchRequest(search_text="memory leak", top=10)
):
    print(result.fields.get("System.Id"), result.fields.get("System.Title"))

# Wiki and package search work the same way
for result in proj.search.search_wiki(SearchRequest(search_text="architecture", top=5)):
    print(result.file_name, result.path)
```

### Project settings

```python
# Policy configurations
configs = proj.settings.list_policy_configurations()
for cfg in proj.settings.iter_policy_configurations():
    print(cfg.is_enabled, cfg.is_blocking, cfg.info.type.display_name)

cfg = proj.settings.get_policy_configuration(config_id)
cfg.update(updated_request)
cfg.delete()

new_cfg = proj.settings.create_policy_configuration(request)

# Policy types
for pt in proj.settings.iter_policy_types():
    print(pt.id, pt.display_name)
pt = proj.settings.get_policy_type(type_id)

# Process info - WITs, behaviors, fields for the project's process template
process = proj.settings.get_process_info()
print(process.name, process.customization_type)
for wit in process.work_item_types:
    print(wit.name, [s.name for s in wit.states])
for behavior in process.behaviors:
    print(behavior.name)
for field in process.project_fields:
    print(field.name, field.field_type)
```

### Environments

```python
# Pipeline environments
for env in proj.pipelines.iter_environments():
    print(env.id, env.name, env.description)

env = proj.pipelines.get_environment("production")

# Create and delete an environment.  A pipeline must be authorised for it
# (else its deployment job waits at Checkpoint.Authorization):
env = proj.pipelines.create_environment("staging", description="Staging slot")
pipeline.authorize_resource(PipelineResourceType.ENVIRONMENT, str(env.id))
env.delete()

# Approval gate checks
for check in env.iter_checks():
    print(check.type.name, check.settings)

# Deployment history
for record in env.iter_deployments(top=10):
    print(record.id, record.result)
```

> **Measured 2026-11-27 (Environments tab):** deployment records cannot be
> written.  `POST` and `PUT` on `environments/{id}/environmentdeploymentrecords`
> answer "does not support http method".  Only a `deployment:` job fills the
> list: a new record appears with the build as `owner`, the stage and job name
> and the times, and the run finishes it.  An environment itself can be created
> with `POST distributedtask/environments` (`{"name": ..., "description": ...}`,
> pyado has no wrapper).  A pipeline must be authorised for the environment
> (`patch_pipeline_permission` with `PipelineResourceType.ENVIRONMENT`) or the
> deployment job waits at "Checkpoint.Authorization" (`inProgress`) until it is.

### Pipeline library - secure files

```python
# Secure files stored in the pipeline library
for sf in proj.pipelines.library.iter_secure_files():
    print(sf.id, sf.name)

sf = proj.pipelines.library.get_secure_file("signing-cert.p12")

# Permanently delete a secure file
sf.delete()
```

### Service endpoints

```python
# Service connections in the project
for endpoint in proj.pipelines.iter_service_endpoints():
    print(endpoint.id, endpoint.name, endpoint.type)

# Properties (no API call after construction)
print(endpoint.id, endpoint.name, endpoint.type)
print(endpoint.url, endpoint.is_ready, endpoint.is_shared)
print(endpoint.authorization_scheme)

# Re-fetch
endpoint.refresh()

# Update a service endpoint
from pyado.raw import ServiceEndpointUpdateRequest, ServiceEndpointProjectReference

endpoint.update(
    ServiceEndpointUpdateRequest(
        id=endpoint.id,
        name=endpoint.name,
        type=endpoint.type,
        url=endpoint.url,
        # ... other fields
    )
)

# Share with additional projects
endpoint.share(
    [
        ServiceEndpointProjectReference(
            project_reference={"id": "<project-id>", "name": "OtherProject"},
            name=endpoint.name,
        )
    ]
)

# Delete from the current project
endpoint.delete()
```

### Agent queues (project-scoped)

```python
# Agent queues are the project-facing view of org-level agent pools
for queue in proj.pipelines.iter_agent_queues():
    print(queue.id, queue.name, queue.pool_id)
queues = proj.pipelines.list_agent_queues()  # list variant

queue = proj.pipelines.get_agent_queue("Default")  # by name
queue = proj.pipelines.get_agent_queue_by_id(42)  # by numeric ID
```

---

## The ApiCall object

> **Raw API:** All functions in this section and below live in `pyado.raw`.
> Import with `from pyado.raw import ApiCall, ...` or `import pyado.raw`.

`ApiCall` is the single credential and URL object that every raw function
accepts as its first argument. It is an immutable [Pydantic] `BaseModel`, so
bad inputs (wrong URL scheme, missing token) are caught immediately on
construction rather than when the first API call fires.

[Pydantic]: https://docs.pydantic.dev/

```python
from pyado.raw import ApiCall, get_session

session = get_session(pat="<your-pat>")

# Project-level - used by the vast majority of functions
api = ApiCall(
    session=session,
    url="https://dev.azure.com/<organisation>/<project>/_apis/",
)

# Organisation-level - needed for iter_projects and cross-project PR listing
org_api = ApiCall(
    session=session,
    url="https://dev.azure.com/<organisation>/_apis/",
)
```

### Scoped API calls

Most `get_*_api_call` helpers derive a scoped `ApiCall` that points at a
specific resource (a repository, a work item, a build, …). Under the hood they
call `build_call()`, which appends path segments and merges query parameters
while keeping the same token.

`ApiCall` is an immutable Pydantic model - `build_call` always returns a *new*
`ApiCall` and never modifies the original.  This makes it safe to derive
multiple scoped calls from a single parent and use them concurrently.

```python
from pyado.raw import (
    get_repository_api_call,
    get_work_item_api_call,
    get_build_api_call,
    get_pull_request_api_call,
)

repo_api = get_repository_api_call(api, repo_id)  # → …/git/repositories/{id}
wi_api = get_work_item_api_call(api, 123)  # → …/wit/workitems/123
build_api = get_build_api_call(api, build_id=1234)  # → …/build/builds/1234
pr_api = get_pull_request_api_call(api, repo_id, pr_id=42)  # → …/git/pullrequests/42
```

You can also call `build_call()` yourself if you need a custom scoped call:

```python
custom = api.build_call("wit", "workitems", 42, version="7.1")
```

### Authentication

Use `get_session` to obtain a session and pass it to `ApiCall`.  Three auth
methods are supported:

```python
from pyado.raw import get_session

# Personal access token
session = get_session(pat="<your-pat>")

# Pre-acquired OAuth bearer token
session = get_session(bearer_token="<token>")

# Any azure-identity TokenCredential (e.g. DefaultAzureCredential)
from azure.identity import DefaultAzureCredential

session = get_session(azure_credentials=DefaultAzureCredential())
```

> **Session reuse.** `ApiCall` holds no HTTP state itself - state lives in the
> session keyed on the token string.  Constructing a new `ApiCall` with the
> same session reuses the same underlying TCP connection pool, so there is no
> penalty for building derived `ApiCall` objects via `build_call` or the
> `get_*_api_call` helpers.

[pat]: https://learn.microsoft.com/en-us/azure/devops/organizations/accounts/use-personal-access-tokens-to-authenticate

### Profile API call

The user-profile endpoint lives on a completely different host
(`app.vssps.visualstudio.com`) and cannot be derived from a project-level
`ApiCall`. Use the dedicated helper:

```python
from pyado.raw import get_session, get_profile_api_call

profile_api = get_profile_api_call(get_session(pat="<your-pat>"))
```

---

## Work items

### Fetching work items

`post_work_items_batch` fetches full work item data in one request (up to 200
IDs per call, the ADO API limit):

```python
from pyado.raw import (
    WorkItemBatchRequest,
    get_work_item_api_call,
    get_work_item,
    post_work_items_batch,
)

items = post_work_items_batch(api, WorkItemBatchRequest(ids=[123, 456, 789]))
for item in items:
    print(item.id, item.fields["System.Title"], item.fields.get("System.State"))
```

To fetch a single item and include its relations (parent links, attached files, …):

```python
from pyado.raw import WorkItemExpand

wi_api = get_work_item_api_call(api, 123)
item = get_work_item(wi_api, expand=WorkItemExpand.RELATIONS)

for relation in item.relations or []:
    print(relation.rel, relation.url)
```

To limit which fields come back (useful for large batches where you only need
a few columns):

```python
items = post_work_items_batch(
    api, WorkItemBatchRequest(ids=ids, fields=["System.Id", "System.Title"])
)
for item in items:
    print(item.id, item.fields["System.Title"])
```

### Querying with WIQL

WIQL (Work Item Query Language) is ADO's SQL-like query language. Use
`post_wiql` to run a query and get back a list of `WorkItemRef` objects. The
refs only contain IDs; pass them to `post_work_items_batch` to get full data:

```python
from pyado.raw import WorkItemBatchRequest, post_wiql, post_work_items_batch

refs = post_wiql(
    api,
    "SELECT [System.Id] FROM WorkItems "
    "WHERE [System.TeamProject] = @project "
    "  AND [System.State] = 'Active' "
    "ORDER BY [System.CreatedDate] DESC",
)
ids = [ref.id for ref in refs]
for item in post_work_items_batch(api, WorkItemBatchRequest(ids=ids)):
    print(item.id, item.fields["System.Title"])
```

### Creating work items

`post_work_item` takes the work item type and a list of JSON Patch
operations (`JsonPatchAdd`). Every ADO field reference name is a
`/fields/<name>` path. Relations (parent links, artifact links, …) can be added
at creation time with a `/relations/-` operation:

```python
from pyado.raw import JsonPatchAdd, WorkItemRelation, post_work_item

parent_link = WorkItemRelation(
    rel="System.LinkTypes.Hierarchy-Reverse",  # parent link
    url="https://dev.azure.com/org/project/_workitems/edit/100",
)
task = post_work_item(
    api,
    "Task",
    [
        JsonPatchAdd(path="/fields/System.Title", value="Investigate memory leak"),
        JsonPatchAdd(
            path="/fields/System.Description",
            value="Heap grows unbounded under load.",
        ),
        JsonPatchAdd(path="/fields/System.AreaPath", value="MyProject\\Backend"),
        JsonPatchAdd(path="/fields/System.AssignedTo", value="jane@example.com"),
        JsonPatchAdd(
            path="/relations/-",
            value=parent_link.model_dump(mode="json", exclude_defaults=True),
        ),
    ],
)
print(f"Created #{task.id}")
```

### Updating work items

`patch_work_item` takes a list of JSON Patch operations. Add a
`/multilineFieldsFormat/<field>` operation to tell ADO to render a text field as
markdown.

> **Why the unusual API shape?** ADO's Work Item Tracking API uses [JSON Patch]
> (RFC 6902) for all mutations - not a regular JSON body.  Every field value and
> every relation is expressed as an `{"op": "add", "path": "/fields/…", "value": …}`
> operation.  The raw layer takes the operations as `JsonPatchAdd` / `JsonPatchRemove`
> models; the OOP layer (`WorkItem.update`) builds them from a plain `fields`
> dict.  Operations of the form `/multilineFieldsFormat/<field>` tell ADO which
> format to use when rendering multiline text in the UI.

[JSON Patch]: https://jsonpatch.com/

```python
from pyado.raw import JsonPatchAdd, get_work_item_api_call, patch_work_item

wi_api = get_work_item_api_call(api, 123)

patch_work_item(
    wi_api,
    [
        JsonPatchAdd(path="/fields/System.State", value="Resolved"),
        JsonPatchAdd(
            path="/fields/System.Description",
            value="## Fix\nReverted the offending commit.",
        ),
        JsonPatchAdd(
            path="/multilineFieldsFormat/System.Description", value="markdown"
        ),
    ],
)
```

### Tags

Tags on a work item are stored internally as a semicolon-and-space-separated
string in the `System.Tags` field (e.g. `"bug; hotfix; reviewed"`). Read the
current tags from `item.fields["System.Tags"]` and write them back with
`patch_work_item`:

```python
from pyado.raw import (
    JsonPatchAdd,
    get_work_item,
    get_work_item_api_call,
    patch_work_item,
)

wi_api = get_work_item_api_call(api, 123)

# Read
item = get_work_item(wi_api)
current_tags = [
    t.strip() for t in (item.fields.get("System.Tags") or "").split(";") if t.strip()
]

# Add a tag (case-insensitive dedup)
if "reviewed" not in [t.lower() for t in current_tags]:
    current_tags.append("reviewed")
patch_work_item(
    wi_api,
    [JsonPatchAdd(path="/fields/System.Tags", value="; ".join(current_tags))],
)
```

> **OOP shortcut:** `wi.add_tag("reviewed")` and `wi.remove_tag("hotfix")` on
> a `WorkItem` object do this automatically.

### Comments

Comments support plain text and markdown:

```python
from pyado.raw import (
    get_work_item_api_call,
    iter_work_item_comments,
    post_work_item_comment,
)

wi_api = get_work_item_api_call(api, 123)

# Read all comments
for comment in iter_work_item_comments(wi_api):
    print(comment.created_by.display_name, comment.text)

# Post a new comment
post_work_item_comment(
    wi_api,
    "Confirmed in staging. Closing.",
    comment_format="markdown",
)
```

### Mailing work items

`ProjectBoards.send_mail` mails a table of work items through the ADO work
item mail service (the same service as *Email query* in the web UI):

```python
proj.boards.send_mail(
    "Sprint review items",
    "Please have a look before Friday.\nhttps://example.com/agenda",
    [user_identity_id],  # identity IDs (UUID) of the recipients
    work_item_ids=[123, 456],
    fields=["System.State", "System.AssignedTo"],  # ID and Title come first
    cc=[another_identity_id],
)

# Or select the work items with a WIQL query
proj.boards.send_mail(
    "Open bugs",
    "Weekly list.",
    [user_identity_id],
    wiql="SELECT [System.Id] FROM workitems WHERE [System.State] = 'Active'",
)
```

Behaviour observed against Azure DevOps Services (the service is barely
documented, and the REST reference omits some of this):

- The sender is the authenticated user, and the mail uses a fixed ADO template
  ("... sent you a work item with a note") followed by a table of the selected
  work items.  It is not a free-form mailer.
- Recipients must be ADO identities.  Plaintext `email_addresses` and
  `unresolved_entity_ids` are accepted by the request model but ADO answers
  them with HTTP 500 (`TF400969` / `TF400898`).
- At least one of `work_item_ids` or `wiql` is required.  Selecting by WIQL
  changes the mail text to "shared a work item query".
- The note is **plain text**: newlines are kept and URLs are auto-linked, but
  HTML tags and markdown are shown literally.  (The REST reference calls the
  body "HTML"; that is wrong.)
- `fields` sets the table columns.  HTML fields such as `System.Description`
  are flattened to text and can make the mail very long, so avoid them.

The raw layer exposes the full request as `pyado.raw.WorkItemMailRequest`
(with `EmailRecipients`) for `post_send_mail`.

### Attaching files

Attachment is a two-step operation. First, upload the file bytes to ADO's
attachment store (returns a permanent URL). Then add an `AttachedFile` relation
to the work item via a patch.

> **Partial failure.** If the second step fails after the file has already been
> uploaded, the file exists in the attachment store but is not linked to any work
> item.  Retrying the call uploads a second copy - ADO does not de-duplicate by
> content.  The orphaned upload does no harm; it is simply inaccessible.

```python
import pathlib
from pyado.raw import (
    get_work_item_api_call,
    post_work_item_attachment_upload,
    patch_work_item,
    JsonPatchAdd,
    WorkItemRelation,
)

wi_api = get_work_item_api_call(api, 123)
report = pathlib.Path("report.html").read_bytes()

# Step 1 - upload
ref = post_work_item_attachment_upload(api, filename="report.html", content=report)
print(ref.url)  # permanent download URL

# Step 2 - link to the work item
attachment = WorkItemRelation(
    rel="AttachedFile", url=ref.url, attributes={"comment": "Test report"}
)
patch_work_item(
    wi_api,
    [
        JsonPatchAdd(
            path="/relations/-",
            value=attachment.model_dump(mode="json", exclude_defaults=True),
        )
    ],
)
```

> **OOP shortcut:** `wi.add_attachment("report.html", content)` does both steps atomically.

### Linking a pull request to a work item

ADO's artifact URL format for a pull request is
`vstfs:///Git/PullRequestId/{project_id}%2F{repo_id}%2F{pr_id}`.
Add an `ArtifactLink` relation via `patch_work_item`:

```python
from pyado.raw import (
    JsonPatchAdd,
    WorkItemRelation,
    get_work_item_api_call,
    patch_work_item,
)

artifact_url = f"vstfs:///Git/PullRequestId/{project_id}%2F{repo_id}%2F{pr_id}"
wi_api = get_work_item_api_call(api, work_item_id)
link = WorkItemRelation(
    rel="ArtifactLink",
    url=artifact_url,
    attributes={"comment": "PR that fixes this"},
)
patch_work_item(
    wi_api,
    [
        JsonPatchAdd(
            path="/relations/-",
            value=link.model_dump(mode="json", exclude_defaults=True),
        )
    ],
)
```

> **OOP shortcut:** `wi.link_pull_request(pr)` constructs the artifact URL and
> patches the relation automatically.

**Linking a build** (`wi.link_build(build)`, relation
`vstfs:///Build/Build/{id}`, name `Build`).  Measured 2026-11-27: the link is
stored on the work item (`rel` `ArtifactLink`) and the build's own
`build/builds/{id}/workitems` endpoint (`build.iter_work_item_ids()`) lists the
work item right away, although the build has no commit that mentions it.  So the
REST view of "related work items" of a build does include ArtifactLinks.  The
count shown on the portal Summary page was not compared (no browser).

### Sprint iterations

```python
from pyado.raw import iter_sprint_iterations

# All sprints for the default team
for sprint in iter_sprint_iterations(api):
    print(sprint.name, sprint.attributes.start_date, sprint.attributes.finish_date)

# Only the current sprint
for sprint in iter_sprint_iterations(api, timeframe_filter="current"):
    print(sprint.name)
```

---

## Pull requests

### Scoped API calls

Most PR functions take either a project-level `ApiCall` or a PR-level one.
Derive the PR-level call once and reuse it:

```python
import uuid
from pyado.raw import RepositoryId, get_repository_api_call, get_pull_request_api_call

repo_id: RepositoryId = uuid.UUID("<repository-uuid>")
repo_api = get_repository_api_call(api, repo_id)
pr_api = get_pull_request_api_call(api, repo_id, pr_id=42)
```

### Listing PRs

```python
from pyado.raw import (
    iter_pull_requests,
    iter_pull_request_commits,
    PullRequestSearchCriteria,
)

# All active PRs (filtered by status)
for pr in iter_pull_requests(
    api, search_criteria=PullRequestSearchCriteria(status="active")
):
    print(pr.pr_id, pr.repository.name, pr.title)

# Returns a list instead of an iterator
prs = list_pull_requests(
    api, search_criteria=PullRequestSearchCriteria(status="completed")
)

# Commits on a PR
for commit in iter_pull_request_commits(pr_api):
    print(commit.commit_id, commit.comment)
commits = list_pull_request_commits(pr_api)  # list variant
```

### Creating and updating PRs

`post_pull_request` creates a PR from a `PullRequestCreateRequest` model.
Branch names must use the full `"refs/heads/..."` format:

```python
from pyado.raw import (
    post_pull_request,
    patch_pull_request,
    PullRequestCreateRequest,
    PullRequestUpdateRequest,
)

pr = post_pull_request(
    repo_api,
    PullRequestCreateRequest(
        title="Add telemetry to the data pipeline",
        source_ref_name="refs/heads/feature/telemetry",
        target_ref_name="refs/heads/main",
        description="Implements #123 - adds structured logging throughout.",
    ),
)
print(f"PR #{pr.pull_request_id}: {pr.url}")

# Update title or description after creation
patch_pull_request(pr_api, PullRequestUpdateRequest(title="Updated title"))
```

> **OOP shortcut:** `repo.create_pull_request(title=..., source_branch="feature/telemetry", target_branch="main")`
> normalises branch names automatically and accepts plain `"feature/telemetry"` syntax.

### Work items linked to a PR

```python
from pyado.raw import iter_pull_request_work_item_ids, list_pull_request_work_item_ids

for wi_id in iter_pull_request_work_item_ids(pr_api):
    print(wi_id)
ids = list_pull_request_work_item_ids(pr_api)  # list variant
```

### Labels

Labels are free-form strings attached to a PR. They are commonly used to
signal state (e.g. `"ready-to-merge"`, `"do-not-merge"`, `"needs-review"`):

```python
from pyado.raw import (
    get_pull_request_labels_details,
    post_pull_request_label,
    delete_pull_request_label,
)

# Read
labels = get_pull_request_labels_details(pr_api)  # → list[PullRequestLabel]

# Add
post_pull_request_label(pr_api, "ready-to-merge")

# Remove
delete_pull_request_label(pr_api, "needs-review")
```

### Review threads

A review thread anchors a conversation to an optional file and line. Threads
without a file path are PR-level comments:

```python
from pyado.raw import (
    iter_pull_request_threads,
    list_pull_request_threads,
    post_pull_request_new_thread,
    post_pull_request_thread_comment,
    patch_pull_request_thread,
    get_pull_request_thread,
    PullRequestThreadRequest,
    PullRequestThreadContext,
    PullRequestThreadPosition,
    PullRequestThreadCommentRequest,
)

# Read all threads
for thread in iter_pull_request_threads(pr_api):
    print(f"Thread {thread.id} ({thread.status})")
    for comment in thread.comments:
        print(f"  {comment.author.display_name}: {comment.content}")
threads = list_pull_request_threads(pr_api)  # list variant

# Create a file-level thread
thread = post_pull_request_new_thread(
    pr_api,
    PullRequestThreadRequest(
        comments=[PullRequestThreadCommentRequest(content="This import is unused.")],
        thread_context=PullRequestThreadContext(
            file_path="/src/pyado/raw/git.py",
            right_file_start=PullRequestThreadPosition(line=42, offset=1),
            right_file_end=PullRequestThreadPosition(line=42, offset=1),
        ),
    ),
)

# Create a PR-level thread (no file)
thread = post_pull_request_new_thread(
    pr_api,
    PullRequestThreadRequest(
        comments=[
            PullRequestThreadCommentRequest(content="Please add a CHANGELOG entry.")
        ],
    ),
)

# Fetch a single thread by ID
thread = get_pull_request_thread(pr_api, thread.id)

# Reply to an existing thread
post_pull_request_thread_comment(
    pr_api, thread.id, "Good catch, fixed in the latest push."
)
```

### Iterations

An iteration is created every time commits are pushed to the PR source branch.
Iterations are useful for diffing exactly what changed since the last review:

```python
from pyado.raw import iter_pull_request_iterations, list_pull_request_iterations

for iteration in iter_pull_request_iterations(pr_api):
    print(iteration.id, iteration.source_ref_commit)
iterations = list_pull_request_iterations(pr_api)  # list variant
```

### Reviewers

```python
from pyado.raw import (
    put_pull_request_reviewer_vote,
    put_pull_request_reviewer,
    delete_pull_request_reviewer,
    get_pull_request_reviewers,
    PullRequestVote,
    PullRequestReviewerRequest,
    PullRequestReviewerVoteRequest,
)

# Cast a vote (approved / approved with suggestions / waiting / rejected / no vote)
put_pull_request_reviewer_vote(
    pr_api,
    "<reviewer-identity-id>",
    PullRequestReviewerVoteRequest(vote=PullRequestVote.APPROVED),
)

# Add or update a reviewer
put_pull_request_reviewer(
    pr_api,
    "<reviewer-identity-id>",
    PullRequestReviewerRequest(is_required=True),
)

# Remove a reviewer
delete_pull_request_reviewer(pr_api, "<reviewer-identity-id>")

# Read current reviewers
reviewers = get_pull_request_reviewers(pr_api)
for reviewer in reviewers:
    print(reviewer.display_name, reviewer.vote)
```

### Status checks

Status checks let external systems (CI, custom tools) post a pass/fail
indicator to a PR that appears in the PR status section:

```python
from pyado.raw import (
    post_pull_request_status,
    PullRequestStatusRequest,
    PullRequestStatusContext,
)

post_pull_request_status(
    pr_api,
    PullRequestStatusRequest(
        context=PullRequestStatusContext(genre="ci", name="integration-tests"),
        description="All 142 tests passed",
        iteration_id=1,
        state="succeeded",
    ),
)
```

### Fetching full PR details

`get_pull_request_details` returns the complete `PullRequestResponse` model for an
existing PR, including merge status, completion options, and linked commits:

```python
from pyado.raw import get_pull_request_details

pr = get_pull_request_details(pr_api)
print(pr.merge_status, pr.last_merge_source_commit)
```

---

## Repository

### Listing repositories

```python
from pyado.raw import iter_repository_details, list_repository_details

for repo in iter_repository_details(api):
    print(repo.id, repo.name, repo.default_branch)
    if repo.parent_repository:
        print(f"  forked from {repo.parent_repository.name}")
repos = list_repository_details(api)  # list variant
```

### Repository info and file listing

```python
from pyado.raw import (
    get_repository_info,
    iter_repository_items,
    list_repository_items,
    RecursionLevel,
)

# Full repository metadata (size, links, fork info, etc.)
info = get_repository_info(repo_api)
print(info.size, info.web_url)

# List files/folders at the repository root
items = list_repository_items(repo_api)
for item in items:
    print(item.path, item.is_folder)

# Recursive listing scoped to a branch
items = list_repository_items(
    repo_api, branch="main", recursion_level=RecursionLevel.ONE_LEVEL
)
```

### Reading file content

```python
from pyado.raw import (
    VersionDescriptorType,
    get_repository_api_call,
    get_repository_item_bytes,
)

repo_api = get_repository_api_call(api, repo_id)

# File at a specific commit SHA or branch
content = get_repository_item_bytes(
    repo_api, "/src/config.json", "abc123", VersionDescriptorType.COMMIT
)

# Returns bytes; decode as needed
print(content.decode())
```

### Commit diff

`iter_commit_diff` paginates automatically and skips folder entries, yielding
only file-level changes.

> **How pagination stops.** The ADO diff endpoint does not return a total count.
> Instead it sets an `allChangesIncluded` flag in the response when the current
> page is the last one.  `iter_commit_diff` inspects this flag after each page
> and stops without issuing a redundant empty request.  Each page request passes
> a `$skip` offset equal to the total number of entries (including folder entries)
> seen so far, because ADO counts folders in the offset even though pyado filters
> them out of the results.

```python
from pyado.raw import get_commit_diff_page

# ADO returns one page at a time; iterate until allChangesIncluded is True
skip = 0
while True:
    page = get_commit_diff_page(
        repo_api, base_commit="abc123", target_commit="def456", skip=skip
    )
    for change in page.changes:
        if change.item and not change.item.is_folder:
            print(change.change_type, change.item.path)
    skip += len(page.changes)
    if page.all_changes_included:
        break
```

> **OOP shortcut:** `repo.iter_commit_diff("abc123", "def456")` handles
> pagination and folder filtering automatically.

### Fetching a single commit

```python
from pyado.raw import get_commit_by_id

commit = get_commit_by_id(repo_api, "abc123")
print(commit.commit_id, commit.comment, commit.author.name)
```

### Last commit touching a file

Useful for cache invalidation or audit trails - find the most recent commit
that modified a specific file via `get_repository_commits`:

```python
from pyado.raw import get_repository_commits, GitCommitSearchCriteria

commits = get_repository_commits(
    repo_api,
    GitCommitSearchCriteria(
        item_path="/config/pipeline.json",
        to_commit_id="def456",
        top=1,
    ),
)
sha = commits[0].commit_id if commits else None
```

### Refs (branches and tags)

```python
from pyado.raw import GitRefFilter, iter_refs

# All refs
for ref in iter_refs(repo_api):
    print(ref.name, ref.object_id)

# Only branches matching a prefix
for ref in iter_refs(repo_api, GitRefFilter(name_filter="heads/release/")):
    print(ref.name)
```

### Repository ACL

Access control lists (ACLs) govern which identities can read, write, or
administer a repository. `get_git_acl` reads the raw security namespace
entries; `make_git_acl_token` builds the security token string used to
scope the query.

```python
from pyado.raw import get_git_acl, make_git_acl_token
import uuid

project_id = uuid.UUID("<project-uuid>")
repo_id = uuid.UUID("<repo-uuid>")

# Token for the whole project (all repos)
token = make_git_acl_token(project_id)

# Token scoped to one repository
token = make_git_acl_token(project_id, repo_id)

# Read the ACL (requires an org-level ApiCall - no project segment, no /_apis suffix)
acl = get_git_acl(org_base_api_call, project_id)
acl = get_git_acl(org_base_api_call, project_id, repo_id)
```

### Branch management

```python
from pyado.raw import GitRefFilter, GitRefUpdate, iter_refs, post_repository_refs

# Create a new branch from an existing commit
post_repository_refs(
    repo_api,
    [
        GitRefUpdate(
            name="refs/heads/feature/new-branch",
            old_object_id="0000000000000000000000000000000000000000",
            new_object_id="abc123",
        )
    ],
)

# Delete a branch (requires the current HEAD SHA for optimistic concurrency)
current_sha = next(
    ref.object_id
    for ref in iter_refs(repo_api, GitRefFilter(name_filter="heads/feature/old-branch"))
)
post_repository_refs(
    repo_api,
    [
        GitRefUpdate(
            name="refs/heads/feature/old-branch",
            old_object_id=current_sha,
            new_object_id="0000000000000000000000000000000000000000",
        )
    ],
)
```

---

## Git push

pyado lets you push file changes to ADO repositories programmatically in a
single API call - no local git required. This is useful for automation that
generates or modifies files directly in ADO (config updates, generated code,
release notes, …).

### Building change objects

Four OOP helpers from `pyado` create the change descriptors:

```python
from pyado import AddFile, EditFile, DeleteFile, RenameFile

AddFile("/path/to/new.json", '{"key": "value"}')  # create new file
EditFile("/path/to/existing.py", new_content)  # overwrite existing file
DeleteFile("/path/to/old.txt")  # delete a file
RenameFile("/path/a.json", "/path/b.json")  # rename without changing content
```

These return objects that can be passed to `repo.commit(...)` (OOP layer) or
converted to `GitPushChange` for direct use with `post_push`.

### `make_ref_update` and `ZERO_SHA`

`make_ref_update` builds the ref-update descriptor for a branch. It needs the
current HEAD SHA because ADO uses *optimistic concurrency* for all ref
mutations: you tell ADO what SHA you expect the branch to be at right now, and
ADO rejects the push if the branch has moved since you read that SHA.  This
means two concurrent pushes to the same branch cannot silently overwrite each
other - one will succeed and the other will receive a conflict error and must
re-read the new HEAD before retrying.

```python
from pyado.raw import GitRefFilter, iter_refs, make_ref_update

current_sha = next(
    ref.object_id for ref in iter_refs(repo_api, GitRefFilter(name_filter="heads/main"))
)
ref_update = make_ref_update("main", current_sha)
```

When pushing to a branch that does not yet exist, use `ZERO_SHA` as the
old commit.  `ZERO_SHA` (`"000...0"`) is git's conventional null SHA meaning
"this ref does not exist yet" - ADO creates the branch only if it is absent,
and rejects the push if it already exists:

```python
from pyado.raw import ZERO_SHA, make_ref_update

ref_update = make_ref_update("feature/new-branch", ZERO_SHA)
```

### Pushing multiple changes

The raw `post_push` function accepts a `GitPushRequest` model directly:

```python
from pyado.raw import (
    get_repository_api_call,
    GitRefFilter,
    iter_refs,
    make_ref_update,
    post_push,
    GitPushRequest,
    GitPushCommit,
    GitPushChange,
    GitPushNewContent,
    GitPushContentType,
)

repo_api = get_repository_api_call(api, repo_id)
current_sha = next(
    ref.object_id for ref in iter_refs(repo_api, GitRefFilter(name_filter="heads/main"))
)

result = post_push(
    repo_api,
    GitPushRequest(
        ref_updates=[make_ref_update("main", current_sha)],
        commits=[
            GitPushCommit(
                comment="chore: update generated config",
                changes=[
                    GitPushChange(
                        change_type="add",
                        item={"path": "/config/new.json"},
                        new_content=GitPushNewContent(
                            content='{"created": true}',
                            content_type=GitPushContentType.raw_text,
                        ),
                    ),
                    GitPushChange(
                        change_type="edit",
                        item={"path": "/config/settings.json"},
                        new_content=GitPushNewContent(
                            content='{"key": "value"}',
                            content_type=GitPushContentType.raw_text,
                        ),
                    ),
                    GitPushChange(
                        change_type="delete",
                        item={"path": "/config/old.json"},
                    ),
                ],
            )
        ],
    ),
)
print(result.push_id, result.commits[0].commit_id)
```

> **OOP shortcut:** `repo.commit("main", "chore: update", [EditFile(...), DeleteFile(...)])` handles
> fetching the current HEAD SHA and building the `GitPushRequest` automatically.

---

## Builds

### Inspecting builds

```python
from pyado.raw import get_build_api_call, get_build_details, iter_timeline_records

build_api = get_build_api_call(api, build_id=1234)

details = get_build_details(build_api)
print(details.id, details.status, details.result, details.source_branch)

# Timeline records show every stage, job, and task with its state and result
for record in iter_timeline_records(build_api):
    print(f"{record.type_name:10}  {record.name:40}  {record.state}/{record.result}")
```

### Listing builds

```python
from pyado.raw import BuildSearchCriteria, BuildStatus, iter_builds

# Builds for a specific pipeline definition
for build in iter_builds(api, search_criteria=BuildSearchCriteria(definition_id=42)):
    print(build.id, build.build_number, build.result)

# Filter to in-progress builds
criteria = BuildSearchCriteria(definition_id=42, status_filter=BuildStatus.IN_PROGRESS)
for build in iter_builds(api, search_criteria=criteria):
    print(build.id)
```

### Queuing a build

```python
from pyado.raw import post_build, BuildQueueRequest

queued = post_build(
    api,
    BuildQueueRequest(
        definition={"id": 42},
        source_branch="refs/heads/main",
        parameters='{"env": "staging", "dry_run": "false"}',
    ),
)
print(f"Build {queued.id} queued - {queued.build_number}")
```

### Build artifacts

```python
from pyado.raw import iter_build_artifacts

for artifact in iter_build_artifacts(build_api):
    print(artifact.name, artifact.resource.download_url)
```

### Build tags

Tags on a build are free-form strings, useful for marking release candidates
or flagging builds for further processing:

```python
from pyado.raw import put_build_tag, iter_build_tags, delete_build_tag

put_build_tag(build_api, "release-candidate")
for tag in iter_build_tags(build_api):
    print(tag)
delete_build_tag(build_api, "release-candidate")
```

### Test runs and code coverage

The build page's **Tests** and **Code Coverage** tabs map onto three classes.
A build can have **many test runs** (for example one per matrix job).  The
coverage is written without a flavor/platform pair, as the real publish task
does (see the note below):

```python
build = project.pipelines.get_build(2482)

for run in build.iter_test_runs():  # TestRun
    print(run.name)
    for result in run.iter_results():  # TestResult (ids restart per run)
        print("  ", result.name, result.outcome)

for entry in build.iter_code_coverage():  # CodeCoverage
    print(entry.status, entry.percent("line"), entry.percent("branch"))

all_results = build.list_test_results()  # flat, like the Tests tab
```

Notes:

* **There is no flavor/platform argument, on purpose.** Azure DevOps stores a
  flavor ("build configuration") and platform on test runs and on coverage, but
  it cannot show them: the Tests tab groups by run name and never displays the
  pair, and the Code Coverage tab's selector listed only "empty | empty" in
  every measured build, including builds where the API held three other pairs.
  The real `PublishTestResults@2` can tag its runs, but the real
  `PublishCodeCoverageResults@2` has no such input and writes only the empty
  pair. Trying to use pairs can cause finalisation problems: in two lab builds
  with tagged test runs and coverage written **only** under non-empty pairs, the
  coverage stayed `inProgress` for 15 minutes (polled every 20 s), while the same
  builds with an empty-pair entry, or without tagged runs, finalised within 30 s.
  Existing builds may still hold entries with a pair; `iter_code_coverage` returns
  them as the API holds them (`entry.flavor`, `entry.platform`).
* `entry.stat("line")` finds a figure by label (case-insensitive prefix, as the
  service renames `line` to `Lines` when the build ends); the server does not
  order the figures.
* A result id is unique only inside its run, so a `TestResult` keeps `result.run`.
* `build.iter_test_runs()` skips deleted runs (the API still lists them with
  state `"255"`, and reading them answers 404); pass `include_deleted=True` to
  see them and use `run.is_deleted` to tell them apart.
* When a build that ran a job ends (an agent job or a server-only job), the
  service finalises the coverage (`status` becomes `finalized`) and, if per-file
  coverage was posted, may add an entry **without a pair** whose figure is derived
  from the files (label `Lines`).  The portal's selector listed only that entry
  (measured).
* The Tests tab shows one row per run with its result count (`(2/2)`).  A run
  without results was not listed, and the summary counted only the completed
  runs.
* The Code Coverage tab shows nothing for a build that ended without running any
  job (for example one cancelled while queued), although the API still returns the
  entries.  A build with only a server job shows it.

Task summaries (the Extensions tab) are written with
`build.add_summaries(record_id, {"name.md": "markdown"})` (record ids from `build.find_task`)
and read with `build.iter_summaries()`.  They need the project **id** in the URL; the method
does that for you.  Coverage is written with `build.publish_code_coverage(files)`
and a report with `build.publish_coverage_report({...})`.  The portal's Code Coverage view
showed only the entry derived from the **last** file upload.

Timeline attachments and the build's file container are on `Build` as well:
`build.iter_attachments(SUMMARY_ATTACHMENT_TYPE)`, `build.iter_container_items()`
and `build.get_container_file(path)`.

### Work items associated with a build

```python
from pyado.raw import iter_build_work_item_ids, iter_work_items_between_builds

# Work items linked directly to this build
for wi_id in iter_build_work_item_ids(build_api):
    print(wi_id)

# Work items introduced between two builds (useful for release notes)
for ref in iter_work_items_between_builds(api, from_build_id=100, to_build_id=200):
    print(ref.id)
```

### Pipeline definitions (classic pipelines)

```python
from pyado.raw import iter_pipeline_definitions

for defn in iter_pipeline_definitions(api):
    print(defn.id, defn.name, defn.path)

# Filter by name substring
for defn in iter_pipeline_definitions(api, name_filter="deploy"):
    print(defn.id, defn.name)
```

---

## Pipeline task callbacks

When an agent job runs a script that needs to communicate back to ADO - for
example to write to the task log, send feed messages, or signal completion -
pyado provides the full set of distributed task plane APIs.

You construct the API calls from the plan, timeline, and job IDs that ADO injects
into the agent environment as `SYSTEM_TEAMFOUNDATIONCOLLECTIONURI`,
`SYSTEM_PLANID`, `SYSTEM_JOBID`, etc.:

```python
import os, uuid
from pyado.raw import get_plan_api_call, get_job_api_call, get_log_api_call

# Values come from ADO agent environment variables
plan_id = uuid.UUID(os.environ["SYSTEM_PLANID"])
timeline_id = uuid.UUID(os.environ["SYSTEM_TIMELINEID"])
job_id = uuid.UUID(os.environ["SYSTEM_JOBID"])
task_id = uuid.UUID(os.environ["SYSTEM_TASKINSTANCEID"])
log_id = int(os.environ.get("SYSTEM_LOGID", "1"))

plan_api = get_plan_api_call(api, hub_name="build", plan_id=plan_id)
job_api = get_job_api_call(api, "build", plan_id, timeline_id, job_id)
log_api = get_log_api_call(api, "build", plan_id, log_id)
```

### Feed messages and log lines

Feed messages appear in the ADO UI next to the task in real time:

```python
from pyado.raw import JobFeedPayload, post_job_feed

lines = ["Step 1 complete", "Starting step 2…"]
post_job_feed(job_api, JobFeedPayload(value=lines, count=len(lines)))
```

Feed lines are transient: they show in a page that is open, within a fraction of
a second, and are gone after a reload.  Build `job_api` for the **job** record
(the task's `parent_id`), not the task record.

Log lines are appended to the persistent task log:

```python
from pyado.raw import post_job_logs

post_job_logs(log_api, "Detailed diagnostic output here.\n")
```

### Signalling task completion

```python
from pyado.raw import JobEventName, JobEventPayload, JobEventResult, post_job_event

post_job_event(
    plan_api,
    JobEventPayload(
        name=JobEventName.TASK_COMPLETED,
        task_id=task_id,
        job_id=job_id,
        result=JobEventResult.SUCCEEDED,  # or FAILED
    ),
)
```

This needs the build's `System.AccessToken`; a PAT is rejected (HTTP 500).

### Updating timeline records

`patch_timeline_records` takes a `TimelineRecordsUpdatePayload` of full
`BuildRecordInfo` objects, which need many required fields.  To create virtual
jobs and tasks or change state, progress and issues, use `TimelineSession`
(next section), which sends only the fields you change.

### Reporting into a build from outside (TimelineSession)

`TimelineSession` lets an external system (a Lambda, a Step Functions
execution) show its progress in the pipeline of an agentless `InvokeRESTAPI`
step: live console lines, a persistent log, virtual jobs and tasks, and the
final `TaskCompleted`.

```python
from pyado import LogLines, TimelineSession

session = TimelineSession.from_tokens(
    org_name="myorg",
    project_id=project_uuid,  # the project UUID, not its name
    build_id=build_id,
    admin_token=pat,  # used for every write except complete()
    system_token=system_token,  # the build's System.AccessToken
)

step = session.resolve_task("Run workflow")  # the step's display name
session.feed(step, "execution started")  # live, not stored

log = LogLines()
log.section("Execution")
with log.group("Input"):
    log.add("bucket: data-lake")
session.append_log(step, log.text())  # waits for ADO to attach the log

phase = session.native_phase(step)
branch = session.create_job("Branch A", under=phase)
validate = session.create_task("Validate", under=branch)
session.append_log(validate, "schema ok", create=True)
session.finish(validate)
session.finish(branch)

session.complete(step)  # System token, before it expires
```

Things to know:

* The portal draws Stage -> Job -> Task.  A virtual job only appears under a
  native Phase, a task only under a job or task; other parents raise
  `AzureDevOpsSessionError`.
* `session.record_id("arn/StateA")` gives a stable id, so a retried Lambda
  updates the same record.  A completed record keeps its `result`, so a rerun
  needs `attempt=2`.  The id comes from the key only: `create_job` and
  `create_task` default the key to the parent id plus the name, but an explicit
  key used under two parents is one record, and after a stage retry a key that
  does not change still names the record under the old job.  With the
  default key you need to do nothing: the parent id is in it.  For an explicit key
  use `session.for_current_attempt(step)` (reads the attempt of the native job from
  the timeline) or `session.for_attempt(n)` (`n` = `SYSTEM_JOBATTEMPT`): they mix
  the attempt into every derived id, and attempt 1 gives the ids of a plain session.
* `TimelineSession` guards against overwriting records ADO created itself (native
  ones) and reads the timeline for that only once per session.  If native records
  may have appeared since (a later step started), call `session.refresh_native()`
  so the next write re-reads them.
* Records you leave `inProgress` take the **build's** result when the build ends
  (`pending` ones become `abandoned`); `complete()` does not close them, so call
  `finish()` first.
* The System token stops working at issue time + the `timeoutInMinutes` of the
  job it was issued to + 15 minutes (measured on agent jobs).  Make sure that job
  outlives the longest expected workflow.  `complete()` raises
  `AzureDevOpsSessionError` instead of sending a call that would fail, and takes
  `result=JobEventResult.SKIPPED` to skip the task without failing the job.
* A session-wide default is `TimelineSession(..., default_icon=StatusIcon.GREY)`;
  `session.iter_previous_attempt_records(record)` reads an earlier attempt.
* The icon colour is chosen with `icon=StatusIcon.GREY` / `StatusIcon.COLOURED`
  (or any `refName`), the position with `order=RecordOrder.FIRST` / `RecordOrder.LAST`;
  the icon cannot be changed after creation (ADO stores a `refName` only the first
  time it is set), so pick it when you create the record.  A Job created `COMPLETED` and a third Task
  level are stored but not drawn, so `create_job` / `create_task` warn.
* Never write a `Stage` record: the build's results page then shows "Build not
  found" for good (the server accepts the write).  `TimelineSession` and
  `update_timeline_records` (oop) raise `AzureDevOpsSessionError`; the raw
  `patch_timeline_records` is a thin transport, only documents the hazard and
  does not refuse it.
* `##[error]` lines are coloured but create no issue; use
  `session.report_issues(...)`.
* Build lines with `LogLines` or `pyado.oop.pipelines.log_format`; they keep the
  markers at the start of the line and neutralise `##[` inside your text.

### Task summaries, test results and coverage reports (raw API)

These fill the build page's **Extensions**, **Tests** and **Code Coverage** tabs
from outside the pipeline.  A PAT is enough; no storage account key is involved.
Everything below was measured against Azure DevOps Services (see
`ADO_TIMELINE_API.md`, section 18).  The project call must end in `/_apis`
(`{org}/{project}/_apis`); the container functions take the organisation call
(`{org}`).

```python
from pyado.raw import (
    SUMMARY_ATTACHMENT_TYPE,
    TestOutcome,
    TestResultCreate,
    TestRunCreate,
    TestRunState,
    TestRunUpdate,
    get_timeline_api_call,
    make_attachment_request,
    get_build_container_id,
    post_test_results,
    post_test_run,
    patch_test_run,
    post_test_result_attachment,
    publish_coverage_report,
    put_record_attachment,
    put_record_summaries,
    iter_build_summaries,
)

# 1. Task summary: a markdown card in the Extensions tab, titled with the name
timeline = get_timeline_api_call(project_api, "build", plan_id, plan_id)
put_record_attachment(
    timeline, record_id, SUMMARY_ATTACHMENT_TYPE, "summary", b"# Result\n\nok"
)
# ... or several cards at once (a dict of name -> markdown), and read them back
put_record_summaries(
    timeline, record_id, {"unit.md": "# Unit\n", "lint.md": "# Lint\n"}
)
for summary in iter_build_summaries(project_api, build_id):
    print(summary.name, summary.record_id)

# 2. Test results: a run, its results, an attachment, then close the run
run = post_test_run(project_api, TestRunCreate(name="pytest", build={"id": build_id}))
refs = post_test_results(
    project_api,
    run.id,
    [
        TestResultCreate(
            test_case_title="test_x",
            automated_test_name="pkg.test_x",
            test_case={"name": "test_x"},
            outcome=TestOutcome.FAILED,
            error_message="boom",
            stack_trace="at x()",
            computer_name="HOST",
        )
    ],
)
post_test_result_attachment(
    project_api, run.id, refs[0].id, make_attachment_request("log.txt", b"...")
)
patch_test_run(project_api, run.id, TestRunUpdate(state=TestRunState.COMPLETED))

# 3. Coverage report: upload the files and link the folder in one call
container_id = get_build_container_id(
    project_api, build_id
)  # or BUILD_CONTAINERID in a job
publish_coverage_report(
    org_api, project_api, build_id, container_id, {"index.html": html_bytes}
)
```

What to expect:

* **Summary:** a `DistributedTask.Core.Summary` attachment (the type `##vso[task.uploadsummary]` writes; the server compares the name case-sensitively) on a Task or Job
  record appears in the **Extensions** tab (not on the Summary tab); the card
  title is the attachment name.  `##vso[task.uploadsummary]` is the same call
  with the file name without its extension as the title.  **A build can hold many
  summaries.**  One is identified by *record + name* (measured): uploading a name a
  record already has **replaces** it, a different name is a second card, and the
  same name on another record is a second summary too.  An empty body is accepted.
  What a card may contain: see [What a summary can contain](#what-a-summary-can-contain).
  **A summary cannot be deleted** (`DELETE` answers HTTP 405 on every route tried); to blank a card, upload an empty or placeholder body over the same name.
  `put_record_summaries` (or `TimelineSession.add_summaries`) writes a whole
  `{name: markdown}` mapping to one record; `iter_build_summaries` (or
  `TimelineSession.iter_summaries`) lists all of them, and `record_id` tells two
  same-named ones apart.
* **Tests:** the failed result's detail pane shows Owner, "on <computer name>",
  Comments, Error message, Stack trace, linked Bugs (`associated_bugs` through
  `patch_test_results`) and attachments.  Create a run with `state` InProgress (the model also allows `NotStarted`)
  and close it with `patch_test_run`; a run created `Completed` is rejected by the
  server (HTTP 400), so `TestRunCreate` does not accept that state.  Do not add `dtlTestEnvironment` or `runTimeout` to a run (HTTP 500).
* **Coverage:** `publish_coverage_report` uploads the files into the folder
  `Code Coverage Report_<buildId>` and links it as an artifact; a folder with an
  `index.html` is rendered in the **Code Coverage** tab (checked live: the
  ReportGenerator page appeared with its per-file links).  `get_build_container_id`
  finds the container from any container artifact of the build, so the build must
  have published something; inside a job use `BUILD_CONTAINERID`.
* **Coverage figures (the Code Coverage tab):**
  `publish_code_coverage(project_api_id, build_id, [FileCoverage(...)])` writes
  what `PublishCodeCoverageResults@2` writes, without the task.  It uploads the
  per-file line status as a blob (`post_file_coverage`, two steps through the
  test-results service) and then the figures (`post_code_coverage`).  What it fills
  depends on the build:
  * **Details** (percentage, line counts, a table per file) and the sub-tabs: call
    it **while the build runs** and let the build end **after a job ran** (an agent
    job or a server-only job; the service then finalises the figures, label `line`
    becomes `Lines`).  A build that is cancelled before a job ran is never
    finalised.
  * **Files** (a folder tree): no checkout and no agent job is needed; what counts
    is `FileCoverage.file_path` (measured on 19 builds, all `checkout: none` or
    server-only):
    * it must be **absolute** (`/...`) or start with `./`; a bare relative path
      (`src/shop/cart.py`) leaves Files empty;
    * it must **end in the path of a file in the build's repository**, counted
      from a top-level directory (`src/shop/cart.py`).  The prefix in front is
      ignored: an agent path, a CodeBuild path (`/codebuild/output/.../src/shop/cart.py`),
      an unrelated prefix and a Windows path all work.  A partial tail
      (`/x/shop/cart.py`) or a bare file name matches nothing;
    * entries that match no repository file are dropped without an error (Details
      still counts them), and the tree keeps the case as posted.
  * The Summary page's **"N % covered"** (next to "N % passed") needs a **test run
    with results** in the build (`post_test_run` and `post_test_results`); without
    one the block reads "Get started", also for the official task.
  Both upload calls are needed: the figures alone leave the tab empty.  The project
  call must use the project **id**.  The older `POST test/codecoverage` answers 204
  and stores nothing; pyado does not use it.  `get_code_coverage` reads the stored
  figures.
* **Reading container files:** `get_container_item_text` returns text and
  decompresses a file that starts with the gzip magic (`1f 8b`).  Files you upload
  yourself come back unchanged.
* **Timing:** writes into a build are accepted while it runs and for at least 13
  minutes after it ended; a PAT write to a build that ended hours earlier was
  refused (HTTP 400 "timeline is in a completed state").  Measured 2026-11-27 on
  one build: a task summary and a test run were still accepted at +1, +5 and
  +10 minutes after the end.  The hours-long boundary stays unmeasured (a lane
  that writes at +30 min, +1 h, +2 h, ... would find it).
* **Reading back:** `list_test_results` / `get_test_result` return the outcome,
  error message, stack trace, comment, computer name, owner and dates;
  `iter_test_result_attachments` / `iter_test_run_attachments` list the files and
  `get_test_attachment_bytes` downloads one (byte for byte, also binary).
  `iter_build_summaries(project_api, build_id)` lists the task summaries of the
  Extensions tab (name, link and owning `record_id`).
  `get_container_item_bytes` is the binary counterpart of `get_container_item_text`.
  `delete_test_run` removes a run with its results.
* **Duration:** the server computes a result's duration from `completed_date -
  started_date`; a separate duration value is ignored, so set both dates.
* **Plan timelines:** `iter_plan_timelines(get_plan_api_call(project_api, "build",
  plan_id))` lists a plan's timelines.  `##vso[task.logdetail]` records are in a
  **second** timeline, not in the root one that `iter_timeline_records` reads;
  `post_plan_timeline` creates an extra one.
* **Not available:** test-result **tags** (no route; `customFields: Tags` fails),
  and iteration details (the call is accepted but nothing was seen to render).


#### What a summary can contain

The **Extensions** tab renders a summary with its own renderer
(`dtc-markdown-renderer`), **not** the wiki's.  Microsoft's documentation says so
([UploadSummary](https://learn.microsoft.com/en-us/azure/devops/pipelines/scripts/logging-commands#uploadsummary-add-some-markdown-content-to-the-build-summary))
and that Markdown in Azure DevOps "doesn't support JavaScript or iframes"
([Markdown syntax](https://learn.microsoft.com/en-us/azure/devops/project/wiki/markdown-guidance)).
Measured on a live organisation (53 cases, `ADO_TIMELINE_API.md` section 18.7):

| Works | Does **not** render (shown as text or a plain code block) |
|---|---|
| headings, bold, italic, strikethrough, inline code | **mermaid** (a fence is a plain code block) |
| nested lists, task lists (disabled checkboxes) | **math** (`$x^2$`, `$$...$$` stay literal) |
| tables with column alignment | footnotes, definition lists |
| fenced and indented code (no highlighting) | `:smile:` emoji shortcodes (the character itself works) |
| block quotes, rules, hard line breaks | images with a `data:` URI |
| `https` links (open in a new tab), `<https://...>` autolinks, relative, `#anchor` and `mailto:` links | a bare URL (not linked) |
| `https` images, Unicode | |

**HTML is allowed through a sanitizer.**

* Kept tags: `b i u s em strong code sup sub kbd mark small`, `h1`-`h6 p div blockquote
  pre hr center br`, `table thead tbody tr th td`, `ul ol li dl dt dd`,
  `details`/`summary` (collapsible sections, also `open`), `span`, `font`, `a`, `img`
  (`https` source), `video`, and `input` of type checkbox or text.
* Kept attributes: inline `style` (colour, background, padding and border work),
  `class`, `id`, `title`, `align`, `border`, `color`, `size`, `width`, `height`.
* Removed or shown as text: `script`, `style`, `svg`, `iframe`, `form`, `button`,
  `select`, `textarea`, `audio`, `object`, `embed`, `meta`, `link`, `base`; every
  `on*` handler and `data-*` attribute; the `href` of a `javascript:` or `data:`
  link.  Nothing executed in the measurements.
* Markdown inside an HTML block works when it is separated by blank lines; HTML
  inside a markdown table cell works.

* A summary can be put on a **Stage, Phase, Job, Task or Checkpoint** record; each
  is drawn as its own card.
* The viewer's **browser requests every external address** in a card (`https`,
  `http` upgraded to `https`, protocol-relative, markdown images, CSS
  `background:url()`, `<video>`).  Images load without CORS headers.  Do not put
  addresses in a summary that you do not want contacted from every viewer's
  browser.
* `[[_TOC_]]` on its own line renders a table of contents of the card's headings.
* Inline `style` is filtered by an allowlist: `width`, `height`, `background`,
  `border`, `padding`, `color`, `font-size`, `font-weight`, `text-align` and
  margins work; `position`, `z-index`, `display`, `opacity` and `@import` are
  removed, so a card cannot cover the page.  `background:url(https://...)` and
  `http://` images are kept, so a card can make the viewer's browser load an
  external address.
* Link schemes: `https`, `http`, `ftp`, `tel`, `mailto`, `file` and `//host` are
  kept; every `javascript:` form (also upper case, with a leading space or as an
  entity), `vbscript:`, `blob:` and `data:` lose their `href`.
* Also not rendered: the `::: mermaid` container, a `KaTeX` fence, the wiki image
  size `![](url =50x50)`, `<ruby>`, `<wbr>`, `<progress>` and `<meter>`.

Write GitHub-style markdown plus simple HTML (`details`, `table`, `span style`,
`font`, `br`); give diagrams and formulas as an external `https` image or as text.

### Environment approvals

```python
from pyado.raw import iter_approvals, patch_approvals, PipelineApprovalUpdateRequest

# List pending approvals in the project
for approval in iter_approvals(api):
    print(approval.id, approval.status, approval.created_on)

# Approve one
patch_approvals(
    api,
    [
        PipelineApprovalUpdateRequest(
            approval_id=approval.id,
            status="approved",
            comment="Verified in staging, LGTM",
        )
    ],
)
```

---

## Test plans, classic releases and the audit log (raw API)

All read functions come as `iter_*` / `list_*` pairs and follow the
`x-ms-continuationtoken` header (plans, suites, test cases, releases) or the
`continuationToken` body field (audit log).

```python
import pyado

# Test plans (project level)
for plan in pyado.iter_test_plans(project_api):
    for suite in pyado.iter_test_suites(project_api, plan.id):
        for case in pyado.iter_test_cases(project_api, plan.id, suite.id):
            print(plan.name, suite.name, case.work_item.id)

# All test runs of a project, not only those of one build
runs = pyado.list_project_test_runs(project_api, top=20)

# Classic releases live on vsrm.dev.azure.com; the project ApiCall is
# re-targeted automatically (see ApiCall.with_host).
for release in pyado.iter_releases(project_api, definition_id=3):
    print(release.id, release.name, release.status)
new = pyado.post_release(project_api, pyado.ReleaseStartRequest(definition_id=3))
pyado.patch_release_environment(
    project_api,
    new.id,
    env_id,
    pyado.ReleaseEnvironmentUpdate(status=pyado.ReleaseEnvironmentStatus.IN_PROGRESS),
)

# Audit log and streams are organisation level on auditservice.dev.azure.com
# (needs "View audit log" / "Manage audit streams" and an Entra-backed org).
for entry in pyado.iter_audit_log(org_api, batch_size=100):
    print(entry.timestamp, entry.action_id, entry.details)
pyado.list_audit_streams(org_api)
```

The same calls are available on the OOP objects, which supply the right
`ApiCall`:

```python
for plan in proj.boards.iter_test_plans(active_only=True):
    suites = proj.boards.list_test_suites(plan.id, as_tree=True)

for release in proj.pipelines.iter_releases(status=pyado.ReleaseStatus.ACTIVE):
    print(release.id, release.name)
release = proj.pipelines.create_release(pyado.ReleaseStartRequest(definition_id=3))

for entry in org.iter_audit_log(start_time=since):
    print(entry.timestamp, entry.action_id)
```

Releases can be filtered and expanded, and test plans, suites and test cases
can be written (**needs the Test Plans licence; not covered by the live test
suite**, see the status list below):

```python
for release in proj.pipelines.iter_releases(
    expand=pyado.ReleaseExpands.ENVIRONMENTS,
    min_created_time=since,
    query_order=pyado.ReleaseQueryOrder.ASCENDING,
):
    ...
plan = pyado.post_test_plan(api, pyado.TestPlanCreateRequest(name="Plan"))
suite = pyado.post_test_suite(
    api,
    plan.id,
    pyado.TestSuiteCreateRequest(name="Suite", parent_suite=plan.root_suite),
)
pyado.post_test_cases(
    api, plan.id, suite.id, [pyado.TestCaseAddRequest.for_work_item(42)]
)
pyado.delete_test_plan(api, plan.id)
pyado.delete_test_case(api, 42)  # work item API refuses test work items
```

Verification status against a live organisation:

- **Releases: verified.**  A one-stage definition (the stage needs one
  phase, e.g. an agentless job; ADO rejects a stage without tasks or jobs),
  a release, an environment patch, the list filters/`$expand`, and
  `delete_release` / `delete_release_definition` were exercised live.  A
  release cannot be deleted while a stage is pending or in progress; retry
  until the stage has finished.
- **Audit log and audit stream listing: verified.**
- **Audit stream creation: docs-only.**  It needs a real external consumer
  (Splunk, Event Hubs, Azure Monitor Log Analytics), so it was not tried.
- **Test plans: read side verified, write side not testable here.**  Listing
  returns an empty list live.  Writing test plans, suites and test cases
  (`post_test_plan`, `delete_test_plan`, `post_test_suite`,
  `delete_test_suite`, `post_test_cases`, `delete_test_case` and their OOP
  wrappers) **needs the Azure DevOps Test Plans licence** (the "Basic + Test
  Plans" access level or the "Manage test plans" permission).  The test
  organisation does not have it (HTTP 403 on `POST testplan/plans`), so these
  functions are **excluded from the live test suite** and only unit-tested
  against mocked responses.  Their request and response models follow the
  Microsoft documentation and have never parsed a live response; check them
  against your own licensed organisation before relying on them.  The work
  item API refuses to delete test work items; `delete_test_case`
  (`DELETE test/testcases/{id}`) is the route that works for them.

---

## Pipeline runs (YAML pipelines)

The `/pipelines` API covers YAML pipelines and their runs as a separate
resource from the older Builds API. Use this when triggering YAML pipelines
or querying run results by pipeline folder and name.

```python
from pyado.raw import (
    iter_pipelines,
    get_pipeline,
    iter_pipeline_runs,
    get_pipeline_run,
    post_pipeline_run,
    PipelineRunRequest,
)

# List all YAML pipelines
for pipeline in iter_pipelines(api):
    print(pipeline.id, pipeline.folder, pipeline.name)

# Fetch a single pipeline's metadata
pipeline = get_pipeline(api, pipeline_id=42)

# List runs (most recent first)
for run in iter_pipeline_runs(api, pipeline_id=42):
    print(run.id, run.state, run.result)

# Fetch a specific run
run = get_pipeline_run(api, pipeline_id=42, run_id=1)

# Trigger a new run with template parameters
run = post_pipeline_run(
    api,
    pipeline_id=42,
    request=PipelineRunRequest(
        template_parameters={"env": "staging", "run_smoke_tests": "true"},
    ),
)
print(f"Run {run.id} started - state: {run.state}")
```

---

## Projects

Organisation-level listing of all projects. Requires an organisation-level
`ApiCall` (see [ApiCall setup](#the-apicall-object)):

```python
from pyado.raw import ApiCall, get_session, iter_projects

org_api = ApiCall(
    session=get_session(pat="<your-pat>"),
    url="https://dev.azure.com/<organisation>/_apis/",
)

for project in iter_projects(org_api):
    print(project.id, project.name, project.state)
```

---

## Variable groups

Variable groups store key/value pairs (including secrets) shared across
pipelines. pyado lets you read and update them programmatically - useful
for automating secret rotation or configuration changes.

```python
from pyado.raw import iter_variable_group_details

# List all variable groups
for vg in iter_variable_group_details(api):
    print(vg.id, vg.name)
    for name, info in vg.variables.items():
        # Secrets have value=None in the response
        print(f"  {name} = {info.value!r}  (secret: {info.is_secret})")
```

### Updating a variable group

You must pass back the `variable_group_project_references` from the existing
group, because ADO uses it to determine which projects the group belongs to:

```python
from pyado.raw import (
    iter_variable_group_details,
    get_variable_group_api_call,
    put_variable_group,
    VariableGroupUpdateRequest,
    VariableInfo,
)

# Fetch the current state of the group you want to update
target_vg = next(vg for vg in iter_variable_group_details(api) if vg.name == "my-group")
vg_api = get_variable_group_api_call(api, target_vg.id)

put_variable_group(
    vg_api,
    VariableGroupUpdateRequest(
        name=target_vg.name,
        variables={
            # Preserve all existing variables, only change what you need to
            **target_vg.variables,
            "MY_VAR": VariableInfo(value="new-value"),
            "SECRET_VAR": VariableInfo(value="new-secret", is_secret=True),
        },
        variable_group_project_references=target_vg.variable_group_project_references,
    ),
)
```

> **Note:** Writing a secret variable (`is_secret=True`) sets it in ADO. Reading
> it back will always return `value=None` - ADO never returns secret values
> through the API.

---

## Profile

The user profile endpoint identifies the authenticated user and requires a
dedicated API call (see [Profile API call](#profile-api-call)):

```python
from pyado.raw import get_session, get_profile_api_call, get_my_profile

profile_api = get_profile_api_call(get_session(pat="<your-pat>"))
me = get_my_profile(profile_api)

print(me.display_name)  # "Jane Smith"
print(me.email_address)  # "jane@example.com"
print(me.id)  # identity UUID string
```

---

## Branch and repository policies

### Listing and fetching policies

```python
from pyado.raw import list_policy_configurations, list_policy_types

configs = list_policy_configurations(project_api_call)
for cfg in configs:
    print(cfg.type.display_name, cfg.id, cfg.is_enabled)

types = list_policy_types(project_api_call)
for pt in types:
    print(pt.id, pt.display_name)
```

### Typed policy models

`pyado` provides one Pydantic model per built-in ADO policy type.  Each model
carries its `POLICY_TYPE_ID`, accepts named fields instead of a raw `dict`,
and produces a ready-to-submit `PolicyConfigurationRequest` via `to_request()`.
The same models support round-trip parsing from an existing policy via
`from_info()` (from a `PolicyConfigurationInfo`) or `from_request()` (from a
`PolicyConfigurationRequest`).

Scopes are passed explicitly as a `scope` list:

- `PolicyScope` - branch-level scope (`repository_id` + `ref_name` +
  `match_kind`).  Build with `PolicyScope(...)` or the helpers
  `PolicyScope.for_default_branch(repo_id)` and
  `PolicyScope.for_prefix(repo_id, "refs/heads/release")`.
- `RepoPolicyScope` - repository-level scope (`repository_id` only).
  Pass `repository_id=None` to target every repository in the project.

**Branch-scoped models** - target a specific branch (or prefix):

| Class | Policy name |
| --- | --- |
| `MinimumReviewersPolicy` | Minimum number of reviewers |
| `CommentRequirementsPolicy` | Comment requirements |
| `WorkItemLinkingPolicy` | Work item linking |
| `MergeStrategyPolicy` | Require a merge strategy |
| `BuildPolicy` | Build (pipeline status check) |
| `RequiredReviewersPolicy` | Required reviewers |
| `StatusPolicy` | Status (external status check) |

**Repository-scoped models** - target an entire repository:

| Class | Policy name |
| --- | --- |
| `GitRepositoryPolicy` | Git repository settings |
| `ReservedNamesPolicy` | Reserved names restriction |
| `PathLengthPolicy` | Path length restriction |
| `FileSizeRestrictionPolicy` | File size restriction |
| `FileNamePolicy` | File name restriction |
| `CommitAuthorEmailPolicy` | Commit author email validation |
| `SearchBranchesPolicy` | Search branches |

All models accept `is_enabled: bool = True` and `is_blocking: bool = True`.

#### Example - create a minimum-reviewers policy

```python
import pyado
from uuid import UUID

repo_id = UUID("2d0a1d19-a496-4858-9c63-b7851549e7eb")
scope = pyado.PolicyScope.for_default_branch(repo_id)

policy = pyado.MinimumReviewersPolicy(
    scope=[scope],
    minimum_approver_count=2,
    creator_vote_counts=False,
    allow_downvotes=False,
    reset_on_source_push=True,
    require_vote_on_last_iteration=False,
    reset_rejections_on_source_push=False,
    block_last_pusher_vote=False,
)
new_config = proj.settings.create_policy_configuration(policy.to_request())
print(new_config.id)
```

#### Example - require squash merge on all release branches

```python
import pyado
from pyado.raw import PolicyScopeMatchKind

scope = pyado.PolicyScope(
    repository_id=UUID("..."),
    ref_name="refs/heads/release",
    match_kind=PolicyScopeMatchKind.PREFIX,
)
policy = pyado.MergeStrategyPolicy(scope=[scope], allow_squash=True)
proj.settings.create_policy_configuration(policy.to_request())
```

#### Example - project-wide file size limit

```python
import pyado

scope = pyado.RepoPolicyScope(repository_id=None)  # all repositories
policy = pyado.FileSizeRestrictionPolicy(
    scope=[scope],
    maximum_git_blob_size_in_bytes=10 * 1024 * 1024,
    use_uncompressed_size=False,
)
proj.settings.create_policy_configuration(policy.to_request())
```

#### Example - read back an existing policy

```python
import pyado

cfg = proj.settings.get_policy_configuration(config_id)
policy = pyado.MinimumReviewersPolicy.from_info(cfg.info)
print(policy.minimum_approver_count, policy.reset_on_source_push)
```

---

## Search

The ADO Search API uses a separate hostname (`almsearch.dev.azure.com`). Use
`get_search_api_call` to build the scoped call:

```python
from pyado.raw import (
    get_search_api_call,
    post_code_search,
    post_work_item_search,
    post_wiki_search,
    post_package_search,
    CodeSearchRequest,
    SearchRequest,
)

search_api = get_search_api_call(api)  # api is an org-level ApiCall

# Full-text code search
for result in post_code_search(
    search_api,
    CodeSearchRequest(search_text="ApiCall", top=25),
):
    print(result.file_name, result.path, result.repository.name)

# Work item search
for result in post_work_item_search(
    search_api,
    SearchRequest(search_text="memory leak", top=10),
):
    print(result.fields.get("System.Id"), result.fields.get("System.Title"))

# Wiki page search
for result in post_wiki_search(
    search_api,
    SearchRequest(search_text="architecture", top=5),
):
    print(result.file_name, result.path)

# Package search (Azure Artifacts)
for result in post_package_search(
    search_api,
    SearchRequest(search_text="pyado", top=5),
):
    print(result.name, result.feed_name)
```

---

## Environments

Pipeline environments are named deployment targets that support approval gates
and deployment history.

```python
from pyado.raw import (
    iter_environments,
    get_environment,
    get_environment_api_call,
    post_environment,
    delete_environment,
    EnvironmentRequest,
    iter_environment_checks,
    iter_environment_deployments,
    EnvironmentId,
)

# List all environments in the project
for env in iter_environments(api):
    print(env.id, env.name, env.description)

# Create / delete (authorise pipelines with patch_pipeline_permission and
# PipelineResourceType.ENVIRONMENT, or deployment jobs wait at
# Checkpoint.Authorization)
created = post_environment(api, EnvironmentRequest(name="staging"))
delete_environment(api, created.id)

# Fetch a single environment
env = get_environment(api, env_id)
env_api = get_environment_api_call(api, env_id)

# Approval gate check configurations
for check in iter_environment_checks(api, env_id):
    print(check.type.name)

# Deployment records
for record in iter_environment_deployments(env_api, top=10):
    print(record.id, record.result)
```

---

## Agents and queues

### Agent pools (org-scoped)

Agent pools are org-level resources. Both Microsoft-hosted and self-hosted
pools are returned:

```python
from pyado.raw import (
    iter_agent_pools,
    list_agent_pools,
    get_agent_pool,
    get_agent_pool_api_call,
    iter_agents,
    list_agents,
)

for pool in iter_agent_pools(org_api):
    print(pool.id, pool.name, pool.is_hosted)
pools = list_agent_pools(org_api)  # list variant

pool = get_agent_pool(org_api, pool_id)
pool_api = get_agent_pool_api_call(org_api, pool_id)

for agent in iter_agents(pool_api):
    print(agent.id, agent.name, agent.status)
agents = list_agents(pool_api)  # list variant
```

### Agent queues (project-scoped)

```python
from pyado.raw import iter_agent_queues, list_agent_queues, get_agent_queue

for queue in iter_agent_queues(api):
    print(queue.id, queue.name)
queues = list_agent_queues(api)  # list variant

queue = get_agent_queue(api, queue_id)
```

### Writing a self-hosted agent

pyado covers the **agent protocol** (registration, authentication, the message
long-poll, job lock and result) but not task execution: running the steps and
reporting their progress is up to your code.  Progress goes through
`TimelineSession` or the plan/timeline/log calls in `pyado.raw`.

The protocol is undocumented; it follows the open-source
`microsoft/azure-pipelines-agent` and has only been exercised against mocks.
Verify against a throw-away pool before relying on it.

```python
from pathlib import Path

from pyado import AgentSession, JobRequestResult
from pyado.raw import generate_agent_keypair, private_key_from_pem, private_key_to_pem

pool = org.get_agent_pool("my-self-hosted-pool")

# One-time: register with a PAT that may manage the pool, keep the key.
key = generate_agent_keypair()
registration = pool.register_agent("my-agent", key, labels=["gpu"])
Path("agent.pem").write_text(private_key_to_pem(key))
# registration.id, registration.authorization.client_id: store them as well.

# Every start: authenticate as the agent (not with the PAT) and poll.
with AgentSession.open(pool, registration, key) as session:
    for job in session.iter_jobs():  # blocks; empty long-polls are skipped
        plan = job.message.plan  # plan / timeline ids for progress reporting
        try:
            run_steps(job.message)  # your code; call job.renew() every few minutes
            job.finish(JobRequestResult.SUCCEEDED)
        except Exception:
            job.finish(JobRequestResult.FAILED)
            raise

pool.delete_agent(registration.id)  # unregister
```

`job.message` exposes the typed key fields; everything else the server sends
(`steps`, `variables`, `resources`, ...) is in `job.message.model_extra`.
Other message types (for example cancellation) are available through
`session.iter_messages()`.  `cryptography` is a required dependency.

---

## Secure files

Secure files are encrypted files stored in the pipeline library (certificates,
provisioning profiles, SSH keys).

```python
from pyado.raw import (
    iter_secure_files,
    get_secure_file,
    get_secure_file_api_call,
    delete_secure_file,
)

for sf in iter_secure_files(api):
    print(sf.id, sf.name)

sf = get_secure_file(api, secure_file_id)
sf_api = get_secure_file_api_call(api, secure_file_id)

delete_secure_file(sf_api)
```

---

## Service endpoints

```python
from pyado.raw import iter_service_endpoints

for endpoint in iter_service_endpoints(api):
    print(endpoint.id, endpoint.name, endpoint.type)
```

---

## Task groups

Task groups are reusable sequences of build/release tasks stored in the
pipeline library. They appear as a single task in classic pipeline definitions.

```python
# List task groups
for tg in proj.pipelines.iter_task_groups():
    print(tg.id, tg.name, tg.description, tg.category)
tgs = proj.pipelines.list_task_groups()  # list variant

# Fetch by name or UUID
tg = proj.pipelines.get_task_group("my-deploy-steps")
tg = proj.pipelines.get_task_group_by_id(task_group_uuid)

# Create a task group
from pyado.raw import TaskGroupCreateRequest

new_tg = proj.pipelines.create_task_group(
    TaskGroupCreateRequest(
        name="my-deploy-steps",
        tasks=[
            {"task": {"id": "<task-uuid>", "versionSpec": "1.*"}, "inputs": {}},
        ],
        description="Standard deploy sequence",
    )
)
print(new_tg.id, new_tg.name)

# Update a task group
from pyado.raw import TaskGroupUpdateRequest

tg.update(TaskGroupUpdateRequest(id=tg.id, name=tg.name, tasks=tg.info.tasks))

# Delete a task group
tg.delete()
```

### Raw API

```python
from pyado.raw import (
    iter_task_groups,
    list_task_groups,
    get_task_group,
    post_task_group,
    put_task_group,
    delete_task_group,
    TaskGroupCreateRequest,
    TaskGroupUpdateRequest,
)

for tg in iter_task_groups(api):
    print(tg.id, tg.name)

new_tg = post_task_group(api, TaskGroupCreateRequest(name="...", tasks=[...]))
put_task_group(
    api, new_tg.id, TaskGroupUpdateRequest(id=new_tg.id, name="...", tasks=[...])
)
delete_task_group(api, new_tg.id)
```

---

## Service hooks

Service hooks let ADO notify external systems (web hooks, Azure Service Bus,
Slack, …) when events occur in the organisation.

```python
# List all subscriptions
for sub in org.iter_hook_subscriptions():
    print(sub.id, sub.publisher_id, sub.event_type, sub.consumer_id)
subs = org.list_hook_subscriptions()  # list variant

# Fetch a single subscription
sub = org.get_hook_subscription(subscription_uuid)

# Create a web-hook subscription
from pyado.raw import HookSubscriptionCreateRequest

new_sub = org.create_hook_subscription(
    HookSubscriptionCreateRequest(
        publisher_id="tfs",
        event_type="build.complete",
        resource_version="1.0",
        consumer_id="webHooks",
        consumer_action_id="httpRequest",
        publisher_inputs={"projectId": "<project-id>"},
        consumer_inputs={"url": "https://hooks.example.com/ado"},
    )
)
print(new_sub.id)

# Update a subscription
from pyado.raw import HookSubscriptionUpdateRequest

org.update_hook_subscription(
    new_sub.id,
    HookSubscriptionUpdateRequest(
        id=new_sub.id,
        publisher_id=new_sub.publisher_id,
        event_type=new_sub.event_type,
        resource_version="1.0",
        consumer_id=new_sub.consumer_id,
        consumer_action_id=new_sub.consumer_action_id,
        consumer_inputs={"url": "https://hooks.example.com/ado-v2"},
    ),
)

# Delete a subscription
org.delete_hook_subscription(new_sub.id)

# List available publishers
for publisher in org.iter_hook_publishers():
    print(publisher.id, publisher.name)
```

### Raw API

```python
from pyado.raw import (
    iter_hook_subscriptions,
    list_hook_subscriptions,
    get_hook_subscription,
    post_hook_subscription,
    put_hook_subscription,
    delete_hook_subscription,
    iter_hook_publishers,
    list_hook_publishers,
    HookSubscriptionCreateRequest,
    HookSubscriptionUpdateRequest,
)

for sub in iter_hook_subscriptions(org_api):
    print(sub.id, sub.event_type)
```

---

## Wikis

```python
from pyado.raw import iter_wikis, get_wiki_pages, WikiId

for wiki in iter_wikis(api):
    print(wiki.id, wiki.name, wiki.type)

pages = get_wiki_pages(api, wiki_id, recursion_level=3)
for page in pages:
    print(page.path, page.is_parent_page)
    for sub_page in page.sub_pages or []:
        print(f"  {sub_page.path}")
```

Updating an existing page needs its current version, which ADO returns in the
`ETag` response header. `get_wiki_page` exposes it as `WikiPageDetail.version`:

```python
from pyado.raw import get_wiki_page, put_wiki_page

page = get_wiki_page(api, wiki_id, "/Overview")
put_wiki_page(api, wiki_id, "/Overview", "# New", version=page.version)
```

---

## Security, boards, team settings and notifications

These raw functions are exported from `pyado.raw`:

| Area | Symbols |
|---|---|
| Errors | `AzureDevOpsError`, `AzureDevOpsNotFoundError` (and the other `AzureDevOps*Error` subclasses) |
| Security ACLs (org-root `ApiCall`) | `AceEntry`, `get_namespace_names`, `get_namespace_actions`, `get_namespace_acl`, `post_namespace_acl`, `delete_namespace_acl`, `get_identities_by_descriptor`, `get_identities_by_subject_descriptor`, `make_git_repo_token`, `make_build_token`, `make_environment_token`, `make_classification_node_token`, `parse_classification_node_token` |
| Graph memberships (VSSPS `ApiCall`) | `list_graph_memberships`, `iter_graph_memberships` |
| Boards (team-scoped `ApiCall`) | `get_boards`, `get_board_columns`, `put_board_columns`, `get_board_rows`, `put_board_rows`, `get_card_settings`, `put_card_settings` |
| Team settings (team-scoped `ApiCall`) | `get_team_settings`, `patch_team_settings`, `get_team_iterations`, `post_team_iteration`, `delete_team_iteration`, `get_team_field_settings`, `patch_team_field_values` |
| Notifications (org `ApiCall`) | `get_notification_subscription`, `post_notification_subscription`, `patch_notification_subscription`, `delete_notification_subscription` |

Area paths: `get_team_field_values` returns only the assigned paths;
`get_team_field_settings` also returns the default path (`TeamFieldSettings`),
and `patch_team_field_values` takes a `TeamFieldSettings`.

---

## Dashboards

Dashboards are team-scoped. Pass a team-level `ApiCall` (derived from the
team's API endpoint) to the dashboard functions:

```python
from pyado.raw import (
    iter_dashboards,
    get_dashboard,
    get_dashboard_api_call,
)

# team_api is a team-level ApiCall
for dashboard in iter_dashboards(team_api):
    print(dashboard.id, dashboard.name)
    for widget in dashboard.widgets or []:
        print(f"  {widget.name}  {widget.widget_type_id}")

dashboard_api = get_dashboard_api_call(team_api, dashboard_id)
dashboard = get_dashboard(dashboard_api)
```

---

## Notification subscriptions

```python
from pyado.raw import (
    iter_notification_subscriptions,
    get_notification_subscription,
    post_notification_subscription,
    patch_notification_subscription,
    delete_notification_subscription,
)

# List all subscriptions
for sub in iter_notification_subscriptions(org_api):
    print(sub.id, sub.description, sub.status)

# Fetch a single subscription by ID
sub = get_notification_subscription(org_api, sub_id)
print(sub.id, sub.description)

# Create a subscription
body = {
    "description": "My subscription",
    "filter": {
        "eventType": "ms.vss-work.workitem-changed",
        "criteria": {},
        "type": "Expression",
    },
    "channel": {"type": "EmailHtml"},
    "subscriber": {"id": "<team-or-user-guid>"},
}
new_sub = post_notification_subscription(org_api, body)
print(new_sub.id)

# Update a subscription (partial update)
updated = patch_notification_subscription(
    org_api, new_sub.id, {"description": "Updated"}
)

# Delete a subscription
delete_notification_subscription(org_api, new_sub.id)
```

> **Note:** Notification subscriptions are org-scoped. Pass an org-level
> `ApiCall` (`https://dev.azure.com/{org}/_apis`) - not a project-level one.

---

## Process info

`get_process_info` collects composite information about a project's work
process template in one call: process metadata, all work item types (with
states, rules, and fields), portfolio backlog behaviors, and project-level
field definitions.

The process template UUID is available via
`ProjectInfo.capabilities.process_template.template_type_id` (use
`raw.get_project()` or `proj.settings.get_project_info()` to fetch it):

```python
from pyado.raw import (
    ApiCall,
    get_session,
    get_project,
    get_process_info,
    ProcessDetail,
)

# Build org-level and project-level API calls
session = get_session(pat="<your-pat>")
org_api = ApiCall(session=session, url="https://dev.azure.com/<org>/_apis/")
proj_api = ApiCall(session=session, url="https://dev.azure.com/<org>/<project>/_apis/")

# Get the template type ID from the project info
project_info = get_project(org_api, "MyProject")
template_id = project_info.capabilities.process_template.template_type_id

process: ProcessDetail = get_process_info(org_api, proj_api, template_id)

print(process.name, process.customization_type)  # "Agile", "inherited"

for wit in process.work_item_types:
    print(wit.name)
    for state in wit.states:
        print(f"  {state.name}  ({state.state_category})")
    for field in wit.fields:
        print(f"  {field.name}  required={field.is_required}")

for behavior in process.behaviors:
    print(behavior.name, behavior.rank)

for field in process.project_fields:
    print(field.name, field.reference_name, field.field_type)
```

> **OOP shortcut:** `proj.settings.get_process_info()` fetches the template
> type ID from the project info automatically.

---

## Process templates

ADO work process templates define the work item types, states, fields, rules,
and behaviors available in a project. The OOP `Process` object exposes full
CRUD for all of these at org scope.

### Listing and fetching processes

```python
# Enumerate all process templates in the organisation
for process in org.iter_processes():
    print(process.id, process.name, process.description)
processes = org.list_processes()  # list variant

# Fetch by UUID
process = org.get_process(process_uuid)
print(process.name)

# Re-fetch after external changes
process.refresh()
```

### Creating and deleting a process

```python
from pyado.raw import ProcessCreateRequest

new_process = org.create_process(
    ProcessCreateRequest(
        name="MyInheritedAgile",
        parent_process_type_id=agile_process_uuid,
        description="Agile + custom fields",
    )
)

new_process.delete()
```

### Work item type mutations

```python
from pyado.raw import ProcessWorkItemTypeCreateRequest, ProcessWorkItemTypeUpdateRequest

# Create a custom work item type
wit = process.create_work_item_type(
    ProcessWorkItemTypeCreateRequest(name="Defect", description="A software defect")
)
print(wit.reference_name)

# Update
process.update_work_item_type(
    wit.reference_name,
    ProcessWorkItemTypeUpdateRequest(description="Updated description"),
)

# Delete
process.delete_work_item_type(wit.reference_name)
```

### State, field, and rule mutations

```python
from pyado.raw import (
    ProcessWorkItemTypeStateCreateRequest,
    ProcessWorkItemTypeFieldAddRequest,
    ProcessWorkItemTypeRuleCreateRequest,
)

# Add a state
state = process.create_work_item_type_state(
    "Custom.Defect",
    ProcessWorkItemTypeStateCreateRequest(name="Triaged", state_category="Proposed"),
)

# Add a field
field = process.add_work_item_type_field(
    "Custom.Defect",
    ProcessWorkItemTypeFieldAddRequest(reference_name="Microsoft.VSTS.Common.Priority"),
)

# Create a rule
rule = process.create_work_item_type_rule(
    "Custom.Defect",
    ProcessWorkItemTypeRuleCreateRequest(name="...", conditions=[...], actions=[...]),
)
```

### Behavior mutations

```python
from pyado.raw import ProcessBehaviorCreateRequest, ProcessBehaviorUpdateRequest

behavior = process.create_behavior(
    ProcessBehaviorCreateRequest(name="MyBacklog", color="0000FF")
)

process.update_behavior(
    behavior.reference_name,
    ProcessBehaviorUpdateRequest(name="MyBacklog", color="FF0000"),
)

process.delete_behavior(behavior.reference_name)
```

---

## Security namespaces and ACLs

ADO's security model is built on *security namespaces* (e.g. "Git Repositories",
"Build", "Environment"). Each namespace defines a set of named permission bits and
holds access control lists (ACLs) keyed by a *security token* string.

> **Scope:** These functions require an **org-root** `ApiCall`
> (`https://dev.azure.com/{org}`) - not a project-level or `/_apis`-suffixed one.

```python
from pyado.raw.core.security import (
    get_namespace_names,
    get_namespace_actions,
    get_namespace_acl,
    post_namespace_acl,
    delete_namespace_acl,
    get_identities_by_descriptor,
    get_identities_by_subject_descriptor,
    AceEntry,
)

# List all namespace names → GUID mapping (lowercased name → GUID)
names = get_namespace_names(org_root_api)
# {"git repositories": "<guid>", "build": "<guid>", ...}

# Get the permission-bit map for a namespace
actions = get_namespace_actions(org_root_api, namespace_id)
# {"GenericRead": 1, "GenericContribute": 2, "ForcePush": 8, ...}

# Read the ACL for a (namespace, token) pair
aces = get_namespace_acl(org_root_api, namespace_id, token)
for ace in aces:
    print(ace.descriptor, ace.allow, ace.deny)

# Write (replace) the ACL - merge=False overwrites the whole token
post_namespace_acl(
    org_root_api,
    namespace_id,
    token,
    [
        AceEntry(descriptor="<storage-key>", allow=3, deny=0),
    ],
    inherit_permissions=True,
)

# Delete the entire ACL for a token
delete_namespace_acl(org_root_api, namespace_id, token)
```

### Security token formats

Common token patterns for the "Git Repositories" namespace (`repoV2`):

| Scope | Token |
|---|---|
| All repos in project | `repoV2/{project_id}` |
| Single repository | `repoV2/{project_id}/{repo_id}` |

For the "CSS" / area namespace, tokens use classification-node GUIDs:
`vstfs:///Classification/Node/{node_guid}`.

Typed builders produce these strings (none of them call the API):

```python
from pyado.raw import (
    make_build_token,
    make_classification_node_token,
    make_environment_token,
    make_git_repo_token,
    parse_classification_node_token,
)

make_git_repo_token(project_id)  # repoV2/{project}
make_git_repo_token(project_id, repo_id)  # repoV2/{project}/{repo}
make_build_token(project_id, definition_id)  # {project}/{definition}
make_environment_token(project_id, env_id)  # Environments/{project}/{env}
make_classification_node_token(root_id, child_id)  # nested area/iteration node
parse_classification_node_token(token)  # -> ["root", "child"] or None
```

### Identity lookups

ADO's ACL entries use *storage-key descriptors*. To work with human-readable
*subject descriptors* (e.g. `vssgp.Uy0x…`), resolve between the two forms:

```python
# Resolve subject descriptors → storage keys (for POST)
resolved = get_identities_by_subject_descriptor(org_root_api, ["vssgp.Uy0x..."])
# {"vssgp.Uy0x...": "<storage-key>"}

# Resolve storage keys → subject descriptors (for reading back)
resolved = get_identities_by_descriptor(org_root_api, ["<storage-key>"])
# {"<storage-key>": "vssgp.Uy0x..."}
```

---

## Group membership (VSSPS graph)

ADO group memberships live on the VSSPS host (`vssps.dev.azure.com`). Use
`get_vssps_api_call` to derive the correct `ApiCall`:

```python
from pyado.raw.core.identity import (
    get_vssps_api_call,
    list_graph_memberships,
    put_graph_membership,
    delete_graph_membership,
)
from pyado.raw import get_session

session = get_session(pat="<your-pat>")
vssps_api = get_vssps_api_call(session, org_name="myorg")

# List all members of a group
members = list_graph_memberships(vssps_api, "vssgp.Uy0x...")
for descriptor in members:
    print(descriptor)

# Add a member to a group
put_graph_membership(
    vssps_api, subject_descriptor="aad.abc123", container_descriptor="vssgp.Uy0x..."
)

# Remove a member from a group
delete_graph_membership(
    vssps_api, subject_descriptor="aad.abc123", container_descriptor="vssgp.Uy0x..."
)
```

> `container_descriptor` is the subject descriptor of the target group (starts with
> `vssgp.`).  Member descriptors for AAD users start with `aad.`.

---

## Classification nodes (areas and iterations) - raw API

The raw `pyado.raw.boards.work_item` module exposes direct CRUD for
classification nodes (the tree nodes that back area paths and iteration paths).
The OOP layer (`proj.boards.create_area`, `proj.boards.create_iteration`, …)
uses these internally; use the raw functions when you need finer control or
operate outside the OOP layer.

```python
from pyado.raw.boards.work_item import (
    ClassificationNodeUrlType,
    ClassificationNodeRequest,
    ClassificationNodePatchRequest,
    ClassificationNodeAttributes,
    get_classification_node,
    post_classification_node,
    patch_classification_node,
    delete_classification_node,
)

AREAS = ClassificationNodeUrlType.AREAS
ITERATIONS = ClassificationNodeUrlType.ITERATIONS

# Read a node by its relative path (empty string = project root)
node = get_classification_node(project_api, "Platform/DevOps", node_type=AREAS, depth=0)
print(node.id, node.name, node.identifier)  # identifier is the GUID

# Create a child node
node = post_classification_node(
    project_api,
    ClassificationNodeRequest(name="Sprint 42"),
    parent_path="Release 2025",
    node_type=ITERATIONS,
)

# Rename or change dates
node = patch_classification_node(
    project_api,
    "Release 2025/Sprint 42",
    ClassificationNodePatchRequest(
        name="Sprint 43",
        attributes=ClassificationNodeAttributes(
            start_date="2025-01-01",
            finish_date="2025-01-14",
        ),
    ),
    node_type=ITERATIONS,
)

# Delete (root nodes cannot be deleted - ADO rejects the request)
delete_classification_node(project_api, "Release 2025/Sprint 43", node_type=ITERATIONS)
```

---

## Board configuration - raw API

Board columns, swimlanes, and card settings are managed through
`pyado.raw.boards.board`. All functions require a **team-scoped** `ApiCall`
(`…/{project_id}/{team_id}/_apis`).

```python
from pyado.raw.boards.board import (
    get_boards,
    get_board_columns,
    put_board_columns,
    get_board_rows,
    put_board_rows,
    get_card_settings,
    put_card_settings,
)

# team_api = ApiCall scoped to {org}/{project_id}/{team_id}/_apis

# List available boards for the team (returns name + id dicts)
boards = get_boards(team_api)
board_id = next(b["id"] for b in boards if b["name"] == "Stories")

# Read columns
columns = get_board_columns(team_api, board_id)
for col in columns:
    print(col["name"], col["columnType"], col["itemLimit"])

# Write columns (pass the full column list back; preserve existing ids)
put_board_columns(team_api, board_id, columns)

# Read swimlanes
rows = get_board_rows(team_api, board_id)

# Write swimlanes
put_board_rows(team_api, board_id, rows)

# Read card settings (returns a raw dict)
settings = get_card_settings(team_api, board_id)

# Write card settings
put_card_settings(team_api, board_id, settings)
```

> **OOP shortcut:** `python_ado_board` in the Terraform provider manages all of
> this as a single resource.

---

## Team settings - raw API

Team work settings (backlog iteration, bugs behaviour, working days, backlog
visibility, iteration subscriptions, area assignments) are managed through
`pyado.raw.boards.team_settings`. All functions require a **team-scoped**
`ApiCall` (`…/{project_id}/{team_id}/_apis`).

```python
from pyado.raw import TeamFieldSettings, TeamFieldValue, get_team_field_settings
from pyado.raw.boards.team_settings import (
    get_team_settings,
    patch_team_settings,
    patch_team_field_values,
    get_team_iterations,
    post_team_iteration,
    delete_team_iteration,
)

# Read current settings (dict with backlogIteration, bugsBehavior, workingDays, etc.)
settings = get_team_settings(team_api)
print(settings["bugsBehavior"], settings["workingDays"])

# Update settings (partial patch - only include keys you want to change)
patch_team_settings(
    team_api,
    {
        "bugsBehavior": "asTasks",
        "workingDays": ["monday", "tuesday", "wednesday", "thursday", "friday"],
        "backlogVisibilities": {
            "Microsoft.EpicCategory": True,
            "Microsoft.FeatureCategory": True,
            "Microsoft.RequirementCategory": True,
        },
    },
)

# Read area path assignments
field_settings = get_team_field_settings(team_api)
print(field_settings.default_value)  # default area path
for entry in field_settings.values:
    print(entry.value, entry.include_children)

# Write area path assignments
patch_team_field_values(
    team_api,
    TeamFieldSettings(
        default_value="MyProject\\Team A",
        values=[TeamFieldValue(value="MyProject\\Team A", include_children=True)],
    ),
)

# Read iteration subscriptions
iterations = get_team_iterations(team_api)
for it in iterations:
    print(it["id"], it["name"])

# Subscribe/unsubscribe the team to an iteration node
added = post_team_iteration(
    team_api, iteration_id=UUID("<classification-node-guid>")
)  # SprintIterationInfo
delete_team_iteration(team_api, iteration_id=UUID("<classification-node-guid>"))
```

---

## Policy configuration - raw API

The typed policy model helpers (see [Branch and repository policies](#branch-and-repository-policies))
are the recommended way to create policies. The raw functions below are useful
when you need to manage policies programmatically without a typed model, or to
read/update/delete an existing policy by its numeric ID.

```python
from pyado.raw.repos.policy import (
    get_policy_configuration_api_call,
    get_policy_configuration,
    post_policy_configuration,
    put_policy_configuration,
    delete_policy_configuration,
    PolicyConfigurationRequest,
    PolicyTypeIdRef,
    PolicyScope,
    PolicyScopeMatchKind,
)

# Derive a policy-scoped ApiCall (appends …/policy/configurations/{id})
policy_api = get_policy_configuration_api_call(project_api, 42)

# Read a single policy configuration
info = get_policy_configuration(policy_api)
print(info.id, info.is_enabled, info.is_blocking, info.settings)

# Create a new policy configuration
info = post_policy_configuration(
    project_api,
    PolicyConfigurationRequest(
        is_enabled=True,
        is_blocking=True,
        type=PolicyTypeIdRef(id="<policy-type-uuid>"),
        settings={
            "scope": [
                {
                    "repositoryId": "<repo-guid>",
                    "refName": "refs/heads/main",
                    "matchKind": "Exact",
                }
            ],
            # ... policy-type-specific settings
        },
    ),
)
print(info.id)

# Replace an existing policy configuration (full PUT)
policy_api = get_policy_configuration_api_call(project_api, info.id)
updated = put_policy_configuration(policy_api, request)

# Delete a policy configuration
delete_policy_configuration(policy_api)
```

---

## Annotated git tags

```python
from pyado.raw import (
    get_repository_api_call,
    post_annotated_tag,
    get_annotated_tag,
    iter_tags,
    delete_tag,
    AnnotatedTagRequest,
    TagName,
)

repo_api = get_repository_api_call(api, repo_id)

# Create an annotated tag
tag = post_annotated_tag(
    repo_api,
    AnnotatedTagRequest(
        name="v1.2.3",
        tagged_object={"objectId": "abc123", "objectType": "commit"},
        message="Release 1.2.3",
    ),
)
print(tag.name, tag.object_id)

# Fetch an existing annotated tag
tag = get_annotated_tag(repo_api, tag_object_id)

# List all tags in the repository
for tag_ref in iter_tags(repo_api):
    print(tag_ref.name, tag_ref.object_id)

# Delete a tag
delete_tag(repo_api, TagName("v1.2.3"))
```
