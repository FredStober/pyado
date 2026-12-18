# Builds

Queue, inspect, cancel and retry builds; timelines, logs, artifacts and tests.

The `Build` object is the entry point for everything that hangs off a build.
The first part of this page uses the OOP layer; the [Raw API](#raw-api)
section shows the underlying functions.

```{mermaid}
flowchart LR
    B["Build"] --> TL["Timeline records<br/>(stages, jobs, tasks)"]
    B --> L["Logs"]
    B --> A["Artifacts"]
    B --> TR["Test runs"]
    TR --> RES["Test results"]
    B --> CC["Code coverage"]
    B --> SUM["Task summaries"]
    B --> WI["Work items"]
```

## Build

```python
build = proj.pipelines.get_build(456)

# Lazy variant: no request until a property needs the build details
lazy = proj.pipelines.get_build(456, lazy=True)
records = proj.pipelines.list_timeline_records(456)  # exactly one request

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
build.force_cancel()  # see the note below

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

# Retention leases and deleting a build (see the warning below)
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

:::{note}
A build stuck in "cancelling" (agent gone) completes when the cancel request is
sent a second time; `force_cancel()` re-reads the build and sends it again.
:::

:::{warning}
A *successful* run holds two retention leases (failed or canceled runs none).
ADO refuses to delete a build while leases exist (HTTP 400 TF900561) or while it
runs (HTTP 403).  Only remove leases of builds you own.
:::

To report progress of an external task into a build's timeline, see
[Pipeline task callbacks](task-callbacks.md) (`TimelineSession`).

## Raw API

The functions below are the lower-level `pyado.raw` layer, for anything the objects above do not cover.

### Builds

#### Inspecting builds

```python
from pyado.raw import get_build_api_call, get_build_details, iter_timeline_records

build_api = get_build_api_call(api, build_id=1234)

details = get_build_details(build_api)
print(details.id, details.status, details.result, details.source_branch)

# Timeline records show every stage, job, and task with its state and result
for record in iter_timeline_records(build_api):
    print(f"{record.type_name:10}  {record.name:40}  {record.state}/{record.result}")
```

#### Listing builds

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

#### Queuing a build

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

#### Build artifacts

```python
from pyado.raw import iter_build_artifacts

for artifact in iter_build_artifacts(build_api):
    print(artifact.name, artifact.resource.download_url)
```

#### Build tags

Tags on a build are free-form strings, useful for marking release candidates
or flagging builds for further processing:

::::{tab-set}

:::{tab-item} Raw API
```python
from pyado.raw import put_build_tag, iter_build_tags, delete_build_tag

put_build_tag(build_api, "release-candidate")
for tag in iter_build_tags(build_api):
    print(tag)
delete_build_tag(build_api, "release-candidate")
```
:::

:::{tab-item} OOP
```python
build.add_tag("release-candidate")
for tag in build.iter_tags():
    print(tag)
build.remove_tag("release-candidate")
```
:::

::::

#### Test runs and code coverage

The build page's **Tests** and **Code Coverage** tabs map onto three classes.
A build can have **many test runs** (for example one per matrix job).  The
coverage is written without a flavor/platform pair, as the real publish task
does (see the notes below).

```{mermaid}
flowchart LR
    B["Build"] -->|"iter_test_runs()"| R["TestRun<br/>(many per build)"]
    R -->|"iter_results()"| T["TestResult<br/>(id unique per run)"]
    B -->|"iter_test_results()"| T
    B -->|"iter_code_coverage()"| C["CodeCoverage"]
    R -.-> TT["Tests tab"]
    C -.-> CT["Code Coverage tab"]
```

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

:::{important}
**There is no flavor/platform argument, on purpose.** Azure DevOps stores a
flavor ("build configuration") and platform on test runs and on coverage, but
it cannot show them: the Tests tab groups by run name and never displays the
pair, and the Code Coverage tab's selector lists only "empty | empty", even for
builds where the API holds other pairs.  The real `PublishTestResults@2` can tag
its runs, but the real `PublishCodeCoverageResults@2` has no such input and
writes only the empty pair.  Using pairs can cause finalisation problems:
coverage written **only** under non-empty pairs can stay `inProgress` for a long
time (many minutes), while a build with an empty-pair entry, or without tagged
runs, finalises within seconds.  Existing builds may still hold entries with a
pair; `iter_code_coverage` returns them as the API holds them (`entry.flavor`,
`entry.platform`).
:::

Details of the Tests and Code Coverage objects:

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
  from the files (label `Lines`).  The portal's selector lists only that entry.
* The Tests tab shows one row per run with its result count (`(2/2)`).  A run
  without results is not listed, and the summary counts only the completed
  runs.

:::{note}
The Code Coverage tab shows nothing for a build that ended without running any
job (for example one cancelled while queued), although the API still returns the
entries.  A build with only a server job shows it.
:::

Task summaries (the Extensions tab) are written with
`build.add_summaries(record_id, {"name.md": "markdown"})` (record ids from `build.find_task`)
and read with `build.iter_summaries()`.  They need the project **id** in the URL; the method
does that for you.  Coverage is written with `build.publish_code_coverage(files)`
and a report with `build.publish_coverage_report({...})`.  The portal's Code Coverage view
shows only the entry derived from the **last** file upload.

Timeline attachments and the build's file container are on `Build` as well:
`build.iter_attachments(SUMMARY_ATTACHMENT_TYPE)`, `build.iter_container_items()`
and `build.get_container_file(path)`.

#### Work items associated with a build

```python
from pyado.raw import iter_build_work_item_ids, iter_work_items_between_builds

# Work items linked directly to this build
for wi_id in iter_build_work_item_ids(build_api):
    print(wi_id)

# Work items introduced between two builds (useful for release notes)
for ref in iter_work_items_between_builds(api, from_build_id=100, to_build_id=200):
    print(ref.id)
```

#### Pipeline definitions (classic pipelines)

```python
from pyado.raw import iter_pipeline_definitions

for defn in iter_pipeline_definitions(api):
    print(defn.id, defn.name, defn.path)

# Filter by name substring
for defn in iter_pipeline_definitions(api, name_filter="deploy"):
    print(defn.id, defn.name)
```
