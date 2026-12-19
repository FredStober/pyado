# Pipeline task callbacks

Write custom agents and agentless tasks that report into a build: live console
lines, persistent logs, virtual jobs and tasks, summaries, test results and
coverage.

## Overview

A build's **timeline** is a flat list of records linked through `parent_id`.
The portal draws it as Stage -> Job -> Task.  Records that Azure DevOps created
itself are **native**; records you add from outside are **virtual**.

```{mermaid}
flowchart TD
    Stage["Stage (native)"] --> Phase["Phase (native)"]
    Phase --> NJob["Job (native)"]
    NJob --> Step["Task: your InvokeRESTAPI step (native)"]
    Phase --> VJob["Job (virtual)"]
    VJob --> VTask["Task (virtual)"]
    VTask --> VSub["Task (virtual, one level deeper)"]

    classDef native fill:#e8eefc,stroke:#4a6fd0
    classDef virtual fill:#e6f6e6,stroke:#3a9a3a
    class Stage,Phase,NJob,Step native
    class VJob,VTask,VSub virtual
```

A virtual job only appears under a native Phase, and a virtual task only under
a job or task.  Never write a `Stage` record (see
[Hazards](#hazards-and-limits)).

Which tool to use depends on where your code runs:

| You want to ... | Use |
|---|---|
| Report from a script inside an agent job | the raw plan, job and log calls ([next section](#reporting-from-inside-an-agent-job)) |
| Show progress of an external workflow in an agentless step | `TimelineSession` (with `TimelineTarget`, `StatusIcon`, `RecordOrder`) |
| Format console and log lines | `LogLines` (or the functions in `pyado.oop.pipelines.log_format`) |
| Add summaries, test runs and coverage to a finished or running build | `Build` (`add_summaries`, `add_test_run`, `publish_code_coverage`, ...) |
| Run a custom self-hosted agent | `pyado_agent.AgentSession` and `AgentJob` (needs `pyado[agent]`; see [Environments and agents](environments-and-agents.md)) |

Everything can be done with the raw functions, but the OOP layer wraps the
plumbing (plan and timeline ids, credentials, log allocation, stable record
ids).  Prefer it unless you need an endpoint it does not cover.  All names are
importable from `pyado` and `pyado.oop`.

## Reporting from inside an agent job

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

:::{note}
Feed lines are transient: they show in a page that is open, within a fraction of
a second, and are gone after a reload.  Build `job_api` for the **job** record
(the task's `parent_id`), not the task record: a post to a task record is
accepted (HTTP 204) and reaches the page, but it only shows at the next redraw
of the pane.  The page has one feed buffer that every task pane shows, so lines
of other jobs and tasks appear too (below).
:::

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

:::{important}
This needs the build's `System.AccessToken`; a PAT is rejected (HTTP 500).
:::

### Updating timeline records

`patch_timeline_records` takes a `TimelineRecordsUpdatePayload` of full
`BuildRecordInfo` objects, which need many required fields.  To create virtual
jobs and tasks or change state, progress and issues, use `TimelineSession`
(next section), which sends only the fields you change.

## Reporting into a build from outside (TimelineSession)

`TimelineSession` lets an external system (a Lambda, a Step Functions
execution) show its progress in the pipeline of an agentless `InvokeRESTAPI`
step: live console lines, a persistent log, virtual jobs and tasks, and the
final `TaskCompleted`.

```{mermaid}
sequenceDiagram
    participant W as Lambda / Step Functions
    participant S as TimelineSession
    participant A as Azure DevOps
    W->>S: resolve_task("Run workflow")
    S->>A: read timeline (admin token)
    W->>S: feed(step, ...)
    S->>A: live console lines (not stored)
    W->>S: append_log(step, text)
    S->>A: persistent log (admin token)
    W->>S: create_job / create_task
    S->>A: virtual records (admin token)
    W->>S: finish(record)
    S->>A: mark record completed (admin token)
    W->>S: complete(step)
    S->>A: TaskCompleted (System token)
    A-->>A: the pipeline continues
```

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

A `TimelineSession` belongs to **one build**.  It holds two credentials: the
admin credential (a PAT) does every record, feed and log write; the System
token (`System.AccessToken` of the pipeline) is only needed for `complete()` and
may be omitted until then.  Records are addressed by `TimelineTarget`, a small
frozen model with `record_id`, `parent_id`, `type_name` and `name`, which the
lookup and `create_*` methods return.

### What to know before you write

#### Record ids and retries

`session.record_id("arn/StateA")` gives a stable id, so a retried Lambda updates
the same record instead of creating a second one.

* A completed record keeps its `result`, so a rerun needs `attempt=2`.
* The id comes from the key only.  `create_job` and `create_task` default the
  key to the parent id plus the name, but an explicit key used under two parents
  is one record, and after a stage retry a key that does not change still names
  the record under the old job.
* With the default key you need to do nothing: the parent id is in it.
* For an explicit key use `session.for_current_attempt(step)` (reads the attempt
  of the native job from the timeline) or `session.for_attempt(n)` (`n` =
  `SYSTEM_JOBATTEMPT`).  They return a session that mixes the attempt into every
  derived id; attempt 1 gives the ids of a plain session.
* `session.iter_previous_attempt_records(record)` reads an earlier attempt.

#### Native records

`TimelineSession` guards against overwriting records ADO created itself (native
ones) and reads the timeline for that only once per session.  If native records
may have appeared since (a later step started), call `session.refresh_native()`
so the next write re-reads them.

#### Finishing records and the step

:::{important}
Records you leave `inProgress` take the **build's** result when the build ends
(`pending` ones become `abandoned`).  `complete()` does not close them, so call
`finish()` first.
:::

:::{warning}
The System token stops working at issue time + the `timeoutInMinutes` of the
job it was issued to + 15 minutes.  Make sure that job outlives the longest
expected workflow.  `complete()` raises `AzureDevOpsSessionError` instead of
sending a call that would fail, and takes `result=JobEventResult.SKIPPED` to
skip the task without failing the job.
:::

#### Icons and ordering

Pick the icon colour with `icon=StatusIcon.COLOURED` (the default),
`StatusIcon.GREY` or any raw `refName`; the session-wide default is
`TimelineSession(..., default_icon=StatusIcon.GREY)`.  Pick the position with
`order=` an integer or `RecordOrder.FIRST` / `RecordOrder.LAST`.

:::{note}
The icon cannot be changed after creation (ADO stores a `refName` only the first
time it is set), so pick it when you create the record.  A Job created
`COMPLETED` and a third Task level are stored but not drawn, so `create_job` /
`create_task` warn.
:::

#### Issues and log markers

* `##[error]` lines are coloured but create no issue; use
  `session.report_issues(...)`.
* Build lines with `LogLines` or `pyado.oop.pipelines.log_format`; they keep the
  markers at the start of the line and neutralise `##[` inside your text.

#### Hazards and limits

:::{warning}
**Never write a `Stage` record.**  The build's results page then shows "Build not
found" for good (the server accepts the write).  `TimelineSession` and
`update_timeline_records` (oop) raise `AzureDevOpsSessionError`; the raw
`patch_timeline_records` is a thin transport, only documents the hazard and does
not refuse it.
:::

Parent rules are enforced: a virtual job needs a native Phase and a task needs a
job or task; other parents raise `AzureDevOpsSessionError`.

### Reference

#### Creating a session

| Constructor | Use |
|---|---|
| `TimelineSession.from_tokens(org_name=, project_id=, build_id=, admin_token=, system_token=None)` | the usual constructor.  `project_id` must be the project **UUID**; the write endpoints reject the name.  The expiry of the System token is read from the token itself. |
| `TimelineSession(admin_call=, system_call=, build_id=, ...)` | takes ready `ApiCall` objects, for callers with their own sessions and for tests. |

#### Finding records

Nothing is written by these methods.

| Method | Returns |
|---|---|
| `resolve_task(display_name)` | the step's own record, found by its display name |
| `find(name, under=None)` | a record by name, optionally below a parent; use it to re-attach in a later invocation |
| `native_phase(step)` | the native Phase that contains the step's job; the parent for virtual jobs |
| `plan_id()` | the plan (= timeline) id of the build |
| `iter_previous_attempt_records(record, attempt=None)` | records of an earlier attempt of a retried record |

#### Writing records

| Method | Effect |
|---|---|
| `create_job(name, under=phase, key=None, attempt=None, state=..., icon=None, order=None)` | a virtual job; `under` must be a native Phase |
| `create_task(name, under=job_or_task, ...)` | a virtual task below a job or another task |
| `set_state(target, state=None, result=None, percent=None)` | state, result or progress of any record |
| `finish(target, result=BuildRecordResult.SUCCEEDED)` | marks a record completed |
| `report_issues(target, issues)` | sets the issues (`BuildIssue`) that feed the Errors and Warnings tabs; the list **replaces** the old one |
| `batch()` | context manager: all writes inside the block go out as one request; it cannot be nested, and the same record twice in one batch is rejected |

#### Live output and logs

| Method | Effect |
|---|---|
| `feed(step, *lines)` | lines for the live console of the step's job; not stored |
| `append_log(target, text, create=False)` | appends to the persistent log; pass `create=True` for a record you created, which has no log yet; a native task's log may take a few seconds to appear, so the call waits |
| `attach_log(target)` | allocates a log and attaches it to a record that has none (`append_log(create=True)` calls this) |

Every append ends with a newline, so two appends never share a line.  Keep one
call near 1 MiB and do not split a multi-byte character across calls.  Text
appended after `complete()` can be read through the logs API but is not shown in
the task pane.

#### Feed and logs of virtual tasks

What the portal shows for a virtual job or task you created (measured against
Azure DevOps Services; one organisation, one portal version):

| Question | Answer |
|---|---|
| Where does a live line go? | `feed(step, ...)` posts to the **job** record.  The page keeps **one buffer** of every feed line it receives, whichever record it was posted to, and shows all of it in the pane of every task or subtask row.  One task cannot be addressed alone: put job and task name in the text.  A job row shows no feed and clears the buffer. |
| Do two jobs interfere? | **Completely.**  Two jobs with two tasks and two subtasks each, 14 producers, one line per second in total: every task and subtask pane showed the lines of **all** producers, both jobs, all levels.  Tag every line. |
| Post to a task record instead? | Accepted (204) and delivered, but the pane is redrawn only when a row is selected or when a line for the selected row's **own job** arrives.  A job post is therefore shown within ~0.2 s and also reveals everything buffered from other records before it; lines posted after it wait for the next one.  `stepId` in the body changed nothing. |
| How fast? | 0.2 s median, 1.6 s at most. |
| How much? | 300 and 1000 lines in one call, and single lines of 20 000 and 200 000 characters, were drawn in full.  A `count` that disagrees with the number of lines is ignored.  The endpoint validates nothing (unknown ids answer 204 too). |
| Does it stay? | Not past the page.  A reload or a new tab starts with an empty buffer.  Selecting a task row shows everything received since the page loaded or since the last job row was selected. |
| After completion? | Lines sent after the record (or its job) was completed were not seen in the measured runs. |
| Persistent log | `append_log(target, text, create=True)`.  The portal reads the log when the page loads: text appended while a pane is open **never appears there** (not after 45 s, not after touching the record, not after selecting the row again).  Reload to see it. |
| Log after completion | Shown on a freshly loaded page, also text appended after the task was finished.  A task finished as `skipped` shows **no log** at all. |
| Completing a virtual record | `finish(...)` (a record PATCH).  `complete(...)` / `TaskCompleted` is for the agentless step only: for a virtual record ADO answers HTTP 500 and nothing changes. |
| Task in a native agent job | Works the same.  Feed lines appear in its pane interleaved with the agent's own live log. |
| Nesting | A task under a task is drawn and selectable; a third level is accepted and not drawn. |

So a workflow that wants live output and a durable record writes **both**:
`feed` for the open page, `append_log` for whoever loads the page later.

```python
session.feed(step, "[branch A] deploying...")  # live, gone after a reload
session.append_log(branch, "deploying...\n", create=True)  # read after a page load
session.finish(branch)  # not session.complete(branch)
```

#### Ids, retries and completion

| Method | Effect |
|---|---|
| `record_id(key, attempt=None)` | derives a stable UUID from a key |
| `for_attempt(n)`, `for_current_attempt(step)` | a session whose ids also carry the job attempt; `attempt` is the attempt a session mixes in |
| `refresh_native()` | discards the cached list of native records |
| `complete(step, succeeded=True, result=None)` | completes the agentless task so the pipeline continues; only the System token can do this, a PAT is rejected; `result=JobEventResult.SKIPPED` skips the task without failing the job |
| `seconds_until_system_token_expires()` | the remaining lifetime, or `None` when unknown |
| `add_summaries(target, {"name.md": markdown})` | attaches cards to a Task or Job record |
| `iter_summaries()` | lists every summary of the build |

See [What a summary can contain](#what-a-summary-can-contain) for summaries.

### A full run

A full run, with a batch for the virtual records:

```python
import pyado
from pyado import BuildRecordResult, LogLines, TimelineSession

session = TimelineSession.from_tokens(
    org_name="myorg",
    project_id=project_uuid,
    build_id=build_id,
    admin_token=pat,
    system_token=system_token,
)
step = session.resolve_task("Run workflow")
session = session.for_current_attempt(step)  # ids survive a stage retry
phase = session.native_phase(step)

try:
    with session.batch():
        branch = session.create_job("Branch A", under=phase)
        load = session.create_task("Load", under=branch)
        check = session.create_task("Check", under=branch, order=pyado.RecordOrder.LAST)

    session.feed(step, "branch A started")
    session.append_log(load, "loaded 1200 rows", create=True)
    session.finish(load)

    session.report_issues(
        check,
        [pyado.BuildIssue(type=pyado.BuildIssueType.WARNING, message="3 rows skipped")],
    )
    session.finish(check, BuildRecordResult.SUCCEEDED_WITH_ISSUES)
    session.finish(branch)
    session.complete(step)
except Exception:
    session.complete(step, succeeded=False)
    raise
```

## LogLines

`LogLines` collects console lines and renders them for one `append_log` or
`feed` call.  It keeps the `##[...]` markers at the start of the line and
neutralises a `##[` inside your own text, so user data cannot forge a marker.

```python
from pyado import LogLines

log = LogLines()
log.section("Deploy")  # ##[section]Deploy
log.command("aws s3 sync . s3://bucket")  # ##[command]...
with log.group("Details"):  # ##[group] ... ##[endgroup]
    log.add("image: app:1.2")
log.warning("slow response")  # coloured, but no build issue
log.error("failed")  # coloured, but no build issue
session.append_log(step, log.text())  # log.lines() gives a list for feed(*lines)
```

Marker lines only colour the text.  Issues come from `report_issues`.  Feed and
log render a line with the same rules (130 shapes, same CSS class and same
visible text in every case found in both).  Two differences: the log collapses
the lines of a `group`, the feed shows them; and in the log a carriage return
drops the text before it while in the feed it starts a new line.  The
module `pyado.oop.pipelines.log_format` also offers the same builders as
plain functions (`error`, `warning`, `debug`, `info`, `section`, `command`,
`group`, `ansi`, `format_line`, `sanitize`) for code that formats a single
line.

## Summaries, test results and coverage

These fill the build page's **Extensions**, **Tests** and **Code Coverage** tabs
from outside the pipeline.  A PAT is enough; no storage account key is involved.

```{mermaid}
flowchart LR
    S["Task summary (markdown card)"] --> E["Extensions tab"]
    R["Test run + results"] --> T["Tests tab"]
    R -. "needed for N % covered" .-> M["Summary page"]
    C["Coverage figures (publish_code_coverage)"] --> CC["Code Coverage tab"]
    H["Coverage report folder (publish_coverage_report)"] --> CC
```

| Tab | You write | OOP (`Build`) | Raw |
|---|---|---|---|
| Extensions | markdown cards on a Task or Job record | `add_summaries` | `put_record_summaries`, `put_record_attachment` |
| Tests | a run, its results, attachments | `add_test_run`, `run.add_results` | `post_test_run`, `post_test_results` |
| Code Coverage | figures and an HTML report | `publish_code_coverage`, `publish_coverage_report` | `post_file_coverage`, `post_code_coverage`, `publish_coverage_report` |

::::{tab-set}

:::{tab-item} OOP (Build)
`Build` offers the same results as the raw tab without any ids or `ApiCall`
objects:

```python
from pyado import FileCoverage, TestOutcome, TestResultCreate

build = proj.pipelines.get_build(build_id)

# Extensions tab: a card per name on a Task or Job record
record = build.find_task(lambda r: r.name == "Report")
build.add_summaries(record.id, {"unit.md": "# Unit\n\nall green"})
for summary in build.iter_summaries():
    print(summary.name, summary.record_id)

# Tests tab
run = build.add_test_run("pytest")
results = run.add_results(
    [
        TestResultCreate(
            test_case_title="test_x",
            automated_test_name="pkg.test_x",
            test_case={"name": "test_x"},
            outcome=TestOutcome.FAILED,
            error_message="boom",
        )
    ]
)
results[0].add_attachment("log.txt", b"...")
results[0].link_bugs([4711])
run.complete()  # a run starts InProgress and must be closed

# Code Coverage tab: figures, and an HTML report folder
build.publish_code_coverage(
    [FileCoverage(file_path="/src/shop/cart.py", line_coverage_status={"1": "covered"})]
)
build.publish_coverage_report({"index.html": html_bytes})
for coverage in build.iter_code_coverage():
    print(coverage.percent("line"))
```
:::

:::{tab-item} Raw API
The project call must end in `/_apis`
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
:::

::::

| Object | Members |
| `Build` | `add_summaries`, `iter_summaries` / `list_summaries`, `iter_attachments` / `list_attachments`, `add_test_run`, `iter_test_runs` / `list_test_runs`, `iter_test_results` / `list_test_results`, `publish_code_coverage`, `publish_coverage_report`, `iter_code_coverage` / `list_code_coverage` |
| `TestRun` | `add_results`, `complete`, `update`, `delete`, `add_attachment`, `iter_results` / `list_results`, `iter_attachments` / `list_attachments`, `get_attachment_bytes`, `refresh` |
| `TestResult` | `outcome`, `name`, `run`, `update`, `link_bugs`, `add_attachment`, `iter_attachments` / `list_attachments`, `get_attachment_bytes` |
| `CodeCoverage` | `flavor`, `platform`, `status`, `stats`, `stat(label)`, `percent(label="line")` |

`Build.add_summaries` and the `TimelineSession` variant differ in scope: the
session works from outside while the build runs and knows the plan, the `Build`
method needs only the build and a record id.  Both overwrite a card of the same
name on the same record.

The path rules of `FileCoverage.file_path`, the timing of writes and the other
behaviour described below apply unchanged to the OOP layer.

### Behaviour of each tab

#### Extensions: task summaries

A `DistributedTask.Core.Summary` attachment (the type `##vso[task.uploadsummary]`
writes; the server compares the name case-sensitively) on a Task or Job record
appears in the **Extensions** tab (not on the Summary tab); the card title is the
attachment name.  `##vso[task.uploadsummary]` is the same call with the file name
without its extension as the title.

* **A build can hold many summaries.**  One is identified by *record + name*:
  uploading a name a record already has **replaces** it, a different name is a
  second card, and the same name on another record is a second summary too.
* An empty body is accepted.
* `put_record_summaries` (or `TimelineSession.add_summaries`) writes a whole
  `{name: markdown}` mapping to one record; `iter_build_summaries` (or
  `TimelineSession.iter_summaries`) lists all of them, and `record_id` tells two
  same-named ones apart.
* What a card may contain: see [What a summary can contain](#what-a-summary-can-contain).

:::{warning}
**A summary cannot be deleted** (`DELETE` answers HTTP 405 on every route).  To
blank a card, upload an empty or placeholder body over the same name.
:::

#### Tests

The failed result's detail pane shows Owner, "on <computer name>", Comments,
Error message, Stack trace, linked Bugs (`associated_bugs` through
`patch_test_results`) and attachments.

:::{important}
Create a run with `state` InProgress (the model also allows `NotStarted`) and
close it with `patch_test_run`.  A run created `Completed` is rejected by the
server (HTTP 400), so `TestRunCreate` does not accept that state.
:::

:::{warning}
Do not add `dtlTestEnvironment` or `runTimeout` to a run (HTTP 500).
:::

#### Coverage report

`publish_coverage_report` uploads the files into the folder
`Code Coverage Report_<buildId>` and links it as an artifact; a folder with an
`index.html` is rendered in the **Code Coverage** tab (for example a
ReportGenerator page with its per-file links).  `get_build_container_id` finds
the container from any container artifact of the build, so the build must have
published something; inside a job use `BUILD_CONTAINERID`.

#### Coverage figures

`publish_code_coverage(project_api_id, build_id, [FileCoverage(...)])` writes
what `PublishCodeCoverageResults@2` writes, without the task.  It uploads the
per-file line status as a blob (`post_file_coverage`, two steps through the
test-results service) and then the figures (`post_code_coverage`).  What it fills
depends on the build:

:::{important}
Both upload calls are needed: the figures alone leave the tab empty.  The project
call must use the project **id**.
:::

**Details** (percentage, line counts, a table per file) and the sub-tabs
: Call it **while the build runs** and let the build end **after a job ran** (an
  agent job or a server-only job; the service then finalises the figures, label
  `line` becomes `Lines`).  A build that is cancelled before a job ran is never
  finalised.

**Files** (a folder tree)
: No checkout and no agent job is needed; what counts is `FileCoverage.file_path`
  (rules below).

**"N % covered"** on the Summary page (next to "N % passed")
: Needs a **test run with results** in the build (`post_test_run` and
  `post_test_results`); without one the block reads "Get started", also for the
  official task.

Rules for `FileCoverage.file_path`:

* It must be **absolute** (`/...`) or start with `./`; a bare relative path
  (`src/shop/cart.py`) leaves Files empty.
* It must **end in the path of a file in the build's repository**, counted from a
  top-level directory (`src/shop/cart.py`).  The prefix in front is ignored: an
  agent path, a CodeBuild path (`/codebuild/output/.../src/shop/cart.py`), an
  unrelated prefix and a Windows path all work.  A partial tail
  (`/x/shop/cart.py`) or a bare file name matches nothing.
* Entries that match no repository file are dropped without an error (Details
  still counts them), and the tree keeps the case as posted.

:::{note}
The older `POST test/codecoverage` answers 204 and stores nothing; pyado does not
use it.  `get_code_coverage` reads the stored figures.
:::

#### Reading and timing

Reading container files
: `get_container_item_text` returns text and decompresses a file that starts with
  the gzip magic (`1f 8b`).  Files you upload yourself come back unchanged.
  `get_container_item_bytes` is the binary counterpart.

Reading back
: `list_test_results` / `get_test_result` return the outcome, error message,
  stack trace, comment, computer name, owner and dates;
  `iter_test_result_attachments` / `iter_test_run_attachments` list the files and
  `get_test_attachment_bytes` downloads one (byte for byte, also binary).
  `iter_build_summaries(project_api, build_id)` lists the task summaries of the
  Extensions tab (name, link and owning `record_id`).  `delete_test_run` removes
  a run with its results.

Duration
: The server computes a result's duration from `completed_date - started_date`; a
  separate duration value is ignored, so set both dates.

Plan timelines
: `iter_plan_timelines(get_plan_api_call(project_api, "build", plan_id))` lists a
  plan's timelines.  `##vso[task.logdetail]` records are in a **second**
  timeline, not in the root one that `iter_timeline_records` reads;
  `post_plan_timeline` creates an extra one.

:::{warning}
**Timing:** writes into a build are accepted while it runs and for at least 13
minutes after it ended; a PAT write to a build that ended hours earlier is
refused (HTTP 400 "timeline is in a completed state").  The exact cut-off between
those two points is not defined.
:::

:::{note}
**Not available:** test-result **tags** (no route; `customFields: Tags` fails),
and iteration details (the call is accepted but nothing is rendered).
:::

### What a summary can contain

The **Extensions** tab renders a summary with its own renderer
(`dtc-markdown-renderer`), **not** the wiki's.  Microsoft's documentation says so
([UploadSummary](https://learn.microsoft.com/en-us/azure/devops/pipelines/scripts/logging-commands#uploadsummary-add-some-markdown-content-to-the-build-summary))
and that Markdown in Azure DevOps "doesn't support JavaScript or iframes"
([Markdown syntax](https://learn.microsoft.com/en-us/azure/devops/project/wiki/markdown-guidance)).
Rendering support of the Extensions tab:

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
  link.  Nothing is executed.
* Markdown inside an HTML block works when it is separated by blank lines; HTML
  inside a markdown table cell works.

* A summary can be put on a **Stage, Phase, Job, Task or Checkpoint** record; each
  is drawn as its own card.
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

:::{tip}
Write GitHub-style markdown plus simple HTML (`details`, `table`, `span style`,
`font`, `br`); give diagrams and formulas as an external `https` image or as text.
:::

:::{warning}
The viewer's **browser requests every external address** in a card (`https`,
`http` upgraded to `https`, protocol-relative, markdown images, CSS
`background:url()`, `<video>`).  Images load without CORS headers.  Do not put
addresses in a summary that you do not want contacted from every viewer's
browser.
:::
