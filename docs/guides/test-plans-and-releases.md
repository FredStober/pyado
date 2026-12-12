# Test plans, classic releases and audit log

Test plans, classic releases and the audit log (raw API only).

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
