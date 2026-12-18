# Test plans, classic releases and audit log

Test plans, classic releases and the audit log (raw API only).

## Overview

All read functions come as `iter_*` / `list_*` pairs and follow the
`x-ms-continuationtoken` header (plans, suites, test cases, releases) or the
`continuationToken` body field (audit log).

| Area | Scope | Host | Notes |
|---|---|---|---|
| Test plans, suites, cases | project | `dev.azure.com` | writing needs the Test Plans licence |
| Classic releases | project | `vsrm.dev.azure.com` | the project `ApiCall` is re-targeted automatically |
| Audit log and streams | organisation | `auditservice.dev.azure.com` | needs "View audit log" / "Manage audit streams" and an Entra-backed org |

Test plans form a hierarchy: a plan has suites, a suite has test cases, and each
test case is a work item.

```{mermaid}
flowchart LR
    Plan["Test plan"] --> Suite["Test suite<br/>(root_suite, nested)"]
    Suite --> Case["Test case<br/>(work item)"]
```

::::{tab-set}

:::{tab-item} Raw API
```python
import pyado

# Test plans (project level)
for plan in pyado.raw.iter_test_plans(project_api):
    for suite in pyado.raw.iter_test_suites(project_api, plan.id):
        for case in pyado.raw.iter_test_cases(project_api, plan.id, suite.id):
            print(plan.name, suite.name, case.work_item.id)

# All test runs of a project, not only those of one build
runs = pyado.raw.list_project_test_runs(project_api, top=20)

# Classic releases live on vsrm.dev.azure.com; the project ApiCall is
# re-targeted automatically (see ApiCall.with_host).
for release in pyado.raw.iter_releases(project_api, definition_id=3):
    print(release.id, release.name, release.status)
new = pyado.raw.post_release(project_api, pyado.ReleaseStartRequest(definition_id=3))
pyado.raw.patch_release_environment(
    project_api,
    new.id,
    env_id,
    pyado.ReleaseEnvironmentUpdate(status=pyado.ReleaseEnvironmentStatus.IN_PROGRESS),
)

# Audit log and streams are organisation level on auditservice.dev.azure.com.
for entry in pyado.raw.iter_audit_log(org_api, batch_size=100):
    print(entry.timestamp, entry.action_id, entry.details)
pyado.raw.list_audit_streams(org_api)
```
:::

:::{tab-item} OOP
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
:::

::::

Releases can be filtered and expanded, and test plans, suites and test cases
can be written (see the notes below):

:::{warning}
Writing test plans needs the Test Plans licence and is not covered by the live
test suite.
:::

```python
for release in proj.pipelines.iter_releases(
    expand=pyado.ReleaseExpands.ENVIRONMENTS,
    min_created_time=since,
    query_order=pyado.ReleaseQueryOrder.ASCENDING,
):
    ...
plan = pyado.raw.post_test_plan(api, pyado.TestPlanCreateRequest(name="Plan"))
suite = pyado.raw.post_test_suite(
    api,
    plan.id,
    pyado.TestSuiteCreateRequest(name="Suite", parent_suite=plan.root_suite),
)
pyado.raw.post_test_cases(
    api, plan.id, suite.id, [pyado.TestCaseAddRequest.for_work_item(42)]
)
pyado.raw.delete_test_plan(api, plan.id)
pyado.raw.delete_test_case(api, 42)  # work item API refuses test work items
```

:::{important}
**Test plans.**  Writing test plans, suites and test cases (`post_test_plan`,
`delete_test_plan`, `post_test_suite`, `delete_test_suite`, `post_test_cases`,
`delete_test_case` and their OOP wrappers) **needs the Azure DevOps Test Plans
licence** (the "Basic + Test Plans" access level or the "Manage test plans"
permission); without it ADO answers HTTP 403.
:::

:::{warning}
These functions are **not covered by the live test suite** and are only
unit-tested against mocked responses.  Their request and response models follow
the Microsoft documentation; check them against your own licensed organisation
before relying on them.
:::

:::{note}
The work item API refuses to delete test work items; `delete_test_case`
(`DELETE test/testcases/{id}`) is the route that works for them.
:::

Notes on the other areas:

Releases
: A one-stage definition needs one phase, e.g. an agentless job; ADO rejects a
  stage without tasks or jobs.  A release cannot be deleted while a stage is
  pending or in progress; retry until the stage has finished.

Audit stream creation
: Needs a real external consumer (Splunk, Event Hubs, Azure Monitor Log
  Analytics).
