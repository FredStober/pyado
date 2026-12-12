# Pipeline task callbacks

Write custom agents and agentless tasks that report into a build.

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
