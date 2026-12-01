# Next steps

State: 2331 unit tests pass at 100 % branch coverage, `ruff`, `mypy` and `ty`
are clean, the Sphinx build is quiet.  **Nothing is committed.**

Everything the feature work needed has been built and removed from this file.
This file now holds the result of a **full code review** (six read-only
reviewers: raw/pipelines+core, the rest of raw, oop/pipelines, the rest of
oop, the test suite, docs and public API).  A review report is a claim, not a
fact, so each finding carries a status:

* **Confirmed** - reproduced here with a small script or by reading the code.
* **From the report** - read in the code by the reviewer, not re-checked here.
* **Needs ADO** - depends on server behaviour that cannot be checked offline;
  verify against a live organisation (or the REST docs) before changing code.

The test organisation has **no Test Plans licence**, so nothing involving test
plan writes can be verified live (see section 6).

---

## 0. Commit first

Run `uv run prek run -a`, then commit in these pieces: pipeline lifecycle;
build helpers (previous attempts, `force_cancel`, plan timelines, default icon,
`refresh_native`); new API areas (`ApiCall.with_host`, test plans, releases,
audit log and their OOP wrappers); environments, `WorkItem.delete(destroy=)`
and the `WorkItem.link_*` cache fix; test and doc changes.

---

## 1. Data-loss and safety risks in the live test suite (fix first)

These tests change data they did not create.  Several leak on every run.

| # | Where | Problem | Fix |
|---|---|---|---|
| 1 | `integration/raw/test_identity.py` (`test_graph_membership_and_entitlement_write`) | **Confirmed** it uses `users[0]` / `groups[0]`, calls `put_graph_membership` then `delete_graph_membership` without checking the membership existed, and `post_user_entitlement` for a real user without reverting.  No `finally`. | Drop the write path, or create a throwaway user/group. |
| 2 | `integration/raw/test_onpremise_pipeline.py` `_wait_for_and_approve` (also `test_agentless_task.py`) | Approves the first *new* pending approval in the whole project; runs of `onpremise` are never cancelled on failure. | Filter approvals by the triggered build id; cancel in `finally`. |
| 3 | `integration/raw/test_pipeline_write.py`, `integration/oop/test_pipeline_write.py` | **Confirmed** they trigger `pipelines[0]` / `defs[0]` (whatever comes first, possibly a deploy pipeline), call `retry()`, and `authorize_resource` permanently; the first triggered run is never cancelled. | Use a dedicated throwaway pipeline like `test_pipeline_lifecycle`. |
| 4 | `integration/oop/test_pipeline_lifecycle.py` | **Confirmed** `finally` calls `pipeline.delete()` even when the build did not reach `completed`; that is the 16-85 minute stuck-build case the docstring warns about. | Delete the definition only when the build is `COMPLETED`; otherwise report the leftover. |
| 5 | `integration/raw/conftest.py` `_exercise_build_tags` (fixture `builds_read`) | A "read" fixture writes tags to `builds[0]` and deliberately leaves `pyado-smoke-c-*` on it. | Tag a build the test created, or drop. |
| 6 | `integration/raw/test_pull_request_write.py`, `integration/oop/test_repository_write.py` | Squash-merge real commits into the first repo's default branch (irreversible); work items and `pyado-smoke-cp/rv-*` refs and the annotated tag `oop-smoke-atag-*` are never deleted; no `try/finally`. | Use a scratch repo; clean in `finally`. |
| 7 | `integration/oop/test_repository_write.py` | `link_work_item` / `set_work_item_refs` modify the org's newest work item, never unlinked. | Link a work item the test created. |
| 8 | `integration/raw/test_variable_group_write.py`, `integration/oop/test_variable_group_write.py` | Mutate an existing group and PUT back the values as read (secrets come back null: possible blanking); leave `_smoke_last_run`. | Create a throwaway group. |
| 9 | `integration/raw/test_teams.py`, `integration/oop/test_project_write.py` | Delete/re-add iteration `[0]` of the first team without `finally`; `oop-smoke-iter/area-*` nodes leak on every run. | Use created nodes; `finally`. |
| 10 | `integration/raw/build_tabs/test_coverage_publish.py:86` | Hard-codes `definition_id=1`; queued build is never cancelled but its branch is deleted underneath it. | Look the definition up; cancel and wait. |
| 11 | Many raw write tests | Writes without `finally`; five different name prefixes (`_smoke_`, `smoke-`, `pyado-smoke-`, `oop-smoke-`, `pyado-it-`). | One helper that creates, registers and always deletes; one prefix. |

`integration/raw/test_coverage.py::test_raw_coverage` **is red whenever
`test.json` exists** (**confirmed**: `glob("*.py")` is non-recursive, so the new
`build_tabs/` package is invisible; 31 functions are still unreferenced with a
recursive scan, e.g. `post_environment`, `patch_build_stage`,
`delete_build_leases`).  Use `rglob`, add references or an explicit skip list.

---

## 2. Real bugs in the library

### 2a. Confirmed here

| # | Where | Defect |
|---|---|---|
| 1 | `raw/pipelines/secure_file.py:34-35` | `created_by`/`modified_by` typed `str`; ADO returns identity objects, so every secure file with an author fails validation. |
| 2 | `raw/_core.py` `build_call` | Merge order `parameters | self.parameters` lets inherited values win (a later `version=` is ignored) and the caller's dict is mutated. |
| 3 | `raw/_core.py` `build_call` | Path segments are not URL-encoded: `a?x=1` / `a#b` / `a/b` change the URL; reviewers name `put_build_tag`, `put_record_attachment`, `patch_build_stage`, `delete_pull_request_label("C#")`, team and work-item-type names.  Encode with `quote(safe="")`, with a raw form for classification paths. |
| 4 | `exceptions.py` | `AzureDevOpsHttpError` / `ThrottledError` do not survive `pickle` (breaks process pools) and `str(exc)` omits the status. |
| 5 | `raw/_core.py:411` | Retry only catches a bare `ConnectionResetError`; `requests` wraps resets in `ConnectionError`, so it never fires in practice, and would replay non-idempotent POST/PATCH if it did. |
| 6 | `raw/repos/git.py` `AccessControlList` | Fields `entries` / `inheritance_deny` do not match the API (`acesDictionary`, `inheritPermissions`): `get_git_acl` / `Repository.list_acl` always return an empty ACL; the unit test hides it with fake data. |
| 7 | `raw/core/audit.py` | `AuditLogEntry.actor_upn` is always `None`: the key is `actorUPN`, the generated alias is `actorUpn`. |
| 8 | `raw/repos/pull_request.py` cherry-pick / revert | Request models send `onto` + `cherryPickRef`/`revertRef` and have no commit list; reviewer says ADO wants `ontoRefName`, `generatedRefName`, `source.commitList`.  The integration test swallows the 400 as "skipped".  Status enums also lack `inProgress`/`abandoned` (**needs ADO** for the exact body). |
| 9 | `oop/pipelines/build.py` | `cancel_run`, `add_tag`, `remove_tag` leave `_info` stale (same bug class as the fixed `WorkItem.link_*`); `cancel()`/`update()`/`force_cancel()` overwrite `_info` with an un-expanded PATCH body. |
| 10 | `oop/boards/work_item.py` | `add_tag`, `remove_tag`, `sync_tags`, `add_attachment` do not invalidate `_info`; `create_child` and `add_link`/`remove_link` leave `self` / the counterpart stale; `remove_link` deletes by cached positional index, so a stale cache can delete the wrong relation. `PullRequest.link_work_item` has the same pattern. |
| 11 | `oop/repos/repository.py` | `check_branch_exists` / `get_branch_head` use a prefix filter without comparing the name: `feature` matches `feature-x`. |
| 12 | `oop/pipelines/timeline_session.py` | `attach_log` / `append_log(create=True)` call `_patch` directly, so they bypass `batch()`; inside a batch `create_task` then `finish` of the same record raises "appears twice" and the whole batch is lost. |
| 13 | `oop/service.py` `get_*_by_url` | Builds `Project(self, name)` directly: not cached (breaks `build.project is wi.project`) and the percent-encoded name is not unquoted (`My%20Proj`). |
| 14 | `raw/repos/pull_request.py:448` | `PullRequestCompletionOptions` defaults to `squash_merge=True, delete_source_branch=True`: completing or creating a PR deletes the source branch unless the caller opts out. |

### 2b. From the reports, plausible, not re-checked

* `_core.py`: `raw=True` skips the login-redirect check, so an expired token
  returns the HTML sign-in page as a log; `get_build_artifact_bytes` swallows
  its own `RuntimeError` and bypasses `_parse_response`; a bearer token from
  `azure_credentials` is never refreshed; `_is_json_patch([])` is true;
  `HtmlTextFilter` raises on void tags; `Retry-After` HTTP dates unsupported.
* `get_container_item_bytes/text` decompress any body starting `1f 8b`, which
  corrupts uploaded `.gz`/`.tgz` files.
* `get_task_group` raises `IndexError` for an unknown id (should be
  `AzureDevOpsNotFoundError`); `VariableGroupInfo` and `BuildIssue` are
  `extra="forbid"`; `put_variable_group` comment about preserving the
  description contradicts the code; `BuildReason` has a non-ADO member and lacks
  real ones; check settings are always parsed as approval settings.
* `oop`: `Build.delete(remove_leases=True)` removes the leases before the
  delete, so a 403 on a running build loses them (check `COMPLETED` first);
  `Pipeline.delete` leaves the deleted pipeline in the service cache;
  `get_build_with_expand` loses the expand on `refresh()`;
  `TestRunState._missing_` maps every unknown state to "deleted" so such runs
  are hidden; `TimelineSession.feed` uses the parent id as job id for a task
  under a task; `_task_depth` warning is wrong inside a batch; `_log_id` uses
  `time.sleep` with an injected clock; `WorkItem.restore()` calls `self.id`
  which re-fetches a soft-deleted item; `PullRequest.sync_tags` and
  `enable/disable_auto_complete` use stale `_info`; `Dashboard.widgets` is empty
  for listed dashboards; `Repository`/`Project` cache hits keep stale info after
  a listing; classification `create_child` leaves the parent stale;
  `iter_work_items_by_ids` does not chunk at 200.
* Model/alias mismatches to verify live: process field `required`/`readOnly`
  vs `isRequired`/`isReadOnly`, `fieldType` vs `type`,
  `WorkItemFieldInfo.required` vs `alwaysRequired`; `get_identities` sends
  `descriptors=` where `subjectDescriptors=` is documented;
  `UserEntitlementCreateRequest.user` needs a descriptor a new user does not
  have and `is_success` is never checked.
* `oop/repos/_pull_request.py` `link_pull_request_work_item` and
  `_work_item.query_work_items` are dead; the duplicated normalisers
  (`create_pipeline`, `make_run_resources`, `_git._full_ref`) disagree on
  `refs/` vs `refs/heads/`; `Project`/`ProjectSettings.get_process_info`,
  dashboards and team methods are duplicated; `Wiki`, `WorkItemType`, `Agent`,
  `TestResult`, `CodeCoverage` have no `refresh()`.

### 2c. Needs ADO (server behaviour)

* **Silent truncation of paged endpoints** (only the first page is read):
  `iter_builds` (so `list_builds` does not return "all"), `iter_refs`/`iter_tags`
  (1000 cap), `get_repository_commits` (OOP docstring says `None` = no limit),
  graph groups/users, `iter_user_entitlements`, `iter_team_members`,
  `iter_pull_request_commits`, `get_pull_request_iteration_changes`
  (`nextSkip`), `iter_work_item_revisions`, plus `iter_pipelines`,
  `iter_environments`, `iter_variable_group_details`, `iter_pipeline_runs`.
  Move `_iter_pages` from `raw/boards/test_plan.py` / `release.py` to `_core`
  and use it everywhere once each endpoint is checked live.
* `ProjectRepos.get_pull_request(pr_id)` without a repo sends
  `searchCriteria.pullRequestId` (probably ignored) and the list endpoint
  defaults to active PRs; use `GET git/pullrequests/{id}`.  The
  `status=None` docstrings ("all PRs") are probably wrong.
* `iter_project_test_runs` probably needs `minLastUpdatedDate` /
  `maxLastUpdatedDate` and `top` without `$`; it was only tested with mocks.
* `start_build(parameters=...)` is documented as template parameters but the
  Build API field is a JSON string of variables.
* `PullRequestReviewerRequest` always sends `vote: 0`, which may reset a vote.

---

## 3. Documentation

All **confirmed** by introspection of the real classes.

* `README.md`, `docs/usage.md`, `docs/AGENT.md` show calls that raise
  `AttributeError`/`TypeError`: `pr.add_label` (real: `add_tag`),
  `repo.get_file_at_branch` (`get_file_by_branch`), `repo.create_tag`
  (`create_git_tag`), `vg.delete_variable` (`unset_variable`),
  `AzureDevOpsService(credential=...)` (real: `azure_credentials`), and others
  listed in the review (`wiki.get_pages`, `repo.delete_file/rename_file/get_acl`,
  `pyado.make_commit`, `wi.get_tags`, `wi.delete_comment`, `team.get_members`).
* Raw examples use wrong arguments: `post_work_items_batch(api, ids=..)`,
  `get_work_item(..., expand_relations=True)`, `iter_refs(.., name_filter=..)`,
  `iter_builds(api, definition_id=..)`, graph membership keywords,
  `get_policy_configuration_api_call(policy_id=)`.
* ~~`docs/AGENT.md` is largely stale~~ **Done 2026-11-28:** regenerated from the code by `scripts/gen_agent_md.py` (pre-commit hook `agent-md` keeps it current; hand-written parts in `docs/_agent_src/`). Old text: (44 of 74 function rows did not exist, the old
  flat `proj.get_repository` layout).  Regenerate it from the code or delete it.
* `docs/quick_reference.md`: the `Project` method table lists 35 methods that do
  not exist (the section objects `repos`, `boards`, `pipelines` are
  undocumented); 257 of 383 raw functions and 37 OOP classes are not mentioned.
* `CLAUDE.md` / `CONTRIBUTING.md`: the "OOP is not re-exported" line is false
  (every class is in `pyado.__all__`); `oop/_build.py` etc. now live in
  subpackages; `raw/<domain>.py` is `raw/<area>/<domain>.py`; the
  hierarchy skips the section objects.
* A script that executes every doc example against the real signatures would
  stop this recurring; `/tmp/rv/docs.py` from the review is a starting point.
* Add a `CHANGELOG.md` (none exists); `pyproject.toml` version is 0.15.0 but the
  latest git tag is v0.10.3, and `scripts` / `oop/smoke_test` paths in the
  coverage, mypy and ty config are dead.

## 4. Public API consistency

* `pyado.__all__` re-exports about 80 raw functions but not 330 others, and 24
  classes raw exports are missing at the top level (`GitMerge*`,
  `GitCherryPick*`, `GitRevert*`, 14 policy `*Settings`).  CLAUDE.md says the top
  level re-exports classes, not functions: pick one rule and apply it to both
  lists, then make `AzureDevOpsSessionError` importable from `pyado.raw`.
* `list_variable_group_details`, `list_graph_groups`, `list_projects` are exported
  but missing from their module's `__all__`.
* Naming-rule violations: list-returning `get_*` functions (`get_boards`,
  `get_board_columns`, `get_board_rows`, `get_team_iterations`,
  `get_repository_commits`, `get_pull_request_reviewers`, `get_wiki_pages`,
  `get_identities`, `get_namespace_acl`, `get_git_acl` ...); `get_*_api_call`
  builders (CLAUDE.md would say `make_`); `boards/board.py`,
  `boards/team_settings.py` and `post/patch_notification_subscription` take or
  return raw dicts although CLAUDE.md forbids it.  Duplicates:
  `get_team_iterations` / `iter_sprint_iterations`, `get_identities` /
  `get_identities_by_descriptor`, `AceEntry` / `AccessControlEntry`.
* OOP code calls `ApiCall` directly in `TimelineSession.plan_id`, `_patch` and
  `Build.add_summaries`, and leaks dicts (`_RecordWrite.log`,
  `Pipeline.start_run(resources=dict)`); `log_format` public helpers are
  neither exported nor `_`-prefixed.

## 5. Test-suite quality

* **Pass-without-testing:** about 60 integration tests `return` silently when the
  org has no matching data (reported as passed, not skipped); older read tests
  fail instead of skipping on 401/403/404.  Replace with `pytest.skip` and share
  `_read_or_skip`.  `test_approvals` asserts nothing; `assert len(x) >= 0` in
  `test_release_read`; `del x` placeholders.
* **Unit tests that cannot catch URL/body bugs** (the double-encoded path bug
  class): `raw/test_wiki.py`, `test_security.py`, `test_board.py`,
  `test_agent.py`, `test_work_item_types.py`, `test_build.py` tag tests assert
  only the parsed canned payload; oop delegation tests only
  `assert_called_once()` without arguments (`test_policy.py`, `test_iteration.py`,
  `test_build_tests.py`, `test_repository.py`).  No direct unit test for
  `get_repository_item_bytes`, `post_repository_refs`, `post_push`, `post_build`,
  `post_work_item`, `patch_work_item`, `post_work_items_batch`, `post_job_feed`,
  `patch_approvals`, `put_pull_request_reviewer(_vote)`.
* Fixtures hide bugs: `AccessControlList` and process-field tests use made-up
  keys; no secure-file fixture has a `createdBy`.  Replace with captured live
  responses (anonymised) wherever possible.
* Session `Random(42)` is shared and order-dependent; `integration/conftest.py`
  checks `Path("test.json")` relative to the cwd; duplicated helpers
  (`make_build_details_dict`, `_page`/`_resp`, inline `ApiCall(...)` in five
  tests) should become fixtures.

## 6. Still blocked (credentials, licence or a browser)

| Area | Needs |
|---|---|
| Test plan writes (`post_test_plan`, `post_test_suite`, `post_test_cases` and deletes) and the plan/suite/case models | The Test Plans licence ("Basic + Test Plans" or "Manage test plans"); the test PAT gets 403. They are **excluded from the live suite** and documented as such. |
| Audit stream creation | A real Splunk / Event Hubs / Log Analytics target and "Manage audit streams". |
| Portal Summary "Related" count; end-to-end run with screenshots | A headless browser (the agent that would have installed one was denied by the auto-mode classifier). |
| Finished-build write boundary (+30 min ... hours) | Time only: a background lane that writes at growing intervals and deletes its own build at the end. |
| Test Case work items | `WorkItem.delete(destroy=True)` is refused for them; route through `delete_test_case`, or document. |

## 7. Gaps found by reviewing the ICS platform consumers

Source: `ics_consumer_review.md` (consumers: `devops-pipeline-meta`,
`devops-pipeline-app`, `devops-ado`).  Second pass: every item was re-checked
against the source, and items 1, 2, 5, 6 and 9 were also tried with scripts (the
retry probe ran against a local TLS server).  The first version of this section
overstated several gaps; the corrected verdicts follow.  None of this is
implemented in pyado.

| # | Verdict | Finding |
|---|---|---|
| 1 | **Alternative exists; the gap is documentation, not a feature** | Callers can already pass `session=` to `AzureDevOpsService` / `ApiCall` with a urllib3 `Retry` mounted.  Tried: a 429 is retried and `Retry-After` is honoured; POST/PATCH are *not* retried unless `allowed_methods=None`; with `raise_on_status=False` an exhausted retry still surfaces as `AzureDevOpsThrottledError` with `retry_after_seconds` set (the default, `raise_on_status=True`, leaks `requests.exceptions.RetryError` instead).  The Terraform provider already does this.  What is missing: a documented recipe (usage.md, with `raise_on_status=False`), and optionally a `retry=` convenience argument.  What urllib3 cannot do: a total deadline across calls (only per-request `retry_after_max` / `backoff_max`).  2a-5 (`ConnectionResetError` retry in `_request`) stays a separate bug. |
| 2 | **Partly an alternative; one real gap** | `ApiCall.build_call(project_guid, "_apis")` and `build_call(project_guid, team_guid, "_apis")` work with GUIDs on an org-*base* call (tried).  The gap: no *public* org-base call.  `AzureDevOpsService.api_call` / `Organization.api_call` end in `/_apis`, so `build_call(guid, "_apis")` on them gives `.../org/_apis/guid/_apis`; the base call exists only as `oop_api.org_base_api_call` (documented as not public), and `get_project(guid)` costs an extra GET.  Proposal: public `AzureDevOpsService.make_project_api_call(project)` / `make_team_api_call(project, team)` (names or GUIDs, no lookup).  `ApiCall.org_scope()`, `.project_scope()` and `.team_scope()` are **not** needed. |
| 3 | **Gap confirmed for boards; alternative for iterations** | No typed models and no OOP wrapper for board columns, rows, card settings or team settings.  For team *iterations*, `iter_sprint_iterations` (typed `SprintIterationInfo`: id, name, path, attributes, url) hits `work/teamsettings/iterations`, which is what the provider's `get_team_iterations` dicts are for; **Unverified** that the two return the same set, so compare before swapping. |
| 4 | **Nice-to-have, not a gap** | `Build.iter_timeline_records()` and `list_timeline_records()` give typed records; the filters the callers apply by hand are one-liners.  An OOP alternative also exists for the handler's `find_job_record` (`proj.pipelines.get_build(id).iter_timeline_records()`, as `is_build_completed` already does); **Unverified** whether the admin token may read what the pipeline token does.  **New, Needs ADO:** the `iter_approvals` docstring says `state=PENDING` "reliably" enumerates every pending approval.  `build_cancel_stale_approvals.py` reports that the endpoint only retains a rolling window of recent approvals even with that filter, so long-stuck gates vanish while their timeline checkpoint stays `inProgress`.  Verify live; if true, fix the docstrings of `iter_approvals` and `Build.iter_approvals`. |
| 5 | **Convenience only** | No `close()` / context manager on `AzureDevOpsService`, but the session is reachable and closable (`svc.api_call.session.close()`) and callers can inject and own the session.  Add `close()` / `__enter__` for tidiness; low priority. |
| 6 | **Misdescribed; the handler's usage is legitimate** | `system_call` already accepts `None`, and `complete()` needs it, so the handler passing one bearer-token call for both roles is correct.  The real limit: `TimelineSession.from_tokens` takes the admin token as a PAT only (`get_session(pat=...)`), always builds a `dev.azure.com` URL, and decodes the System token's expiry.  Proposal: `admin_bearer_token=` (or reuse `system_token`) in `from_tokens`; then the handler can drop its hand-built `ApiCall`.  Also note `from_tokens` expects the project **UUID**. |
| 7 | **Typing gap only** | `Repository.get_pull_request()` always fetches `PullRequestResponse` (`oop/repos/repository.py:175`), so the consumers' `isinstance` checks never fail at run time; they exist only to narrow the `PullRequestListItem | PullRequestResponse` union.  `PullRequest` exposes `title` / `description` as properties but not `is_draft`, `merge_status` or `completion_options`.  Proposal: a `PullRequest.details` property (cached `PullRequestResponse`), or make `get_pull_request` return a narrower type. |
| 8 | **Alternative exists; not clearly better** | `ProjectBoards.get_iteration_node`, `create_iteration(name, parent_path, start_date=, finish_date=)`, `get_area_node`, `create_area`, and `Iteration`/`Area` `.update()`, `.delete()`, `.create_child()` cover the provider's operations.  Cost: a `Project` object per project (an extra GET), against a provider designed around a stateless `ApiCall`.  Possible bug: `Iteration.update` only builds `attributes` when a date is truthy, so dates cannot be cleared and a one-sided update may send the other date as null (**Unverified**: check whether `None` is dropped when dumped). |
| 9 | **Not a gap for ICS** | `AzureDevOpsService(org_url=...)` accepts any `https://dev.azure.com/{org}` URL and also reads `SYSTEM_TEAMFOUNDATIONCOLLECTIONURI` (tried).  `https://{org}.visualstudio.com/` raises `ValueError`, and the host is always `dev.azure.com`; that only matters for legacy or on-prem URLs, and the handler's collection URI is `dev.azure.com`. |

Related existing items that hit these consumers: 2a-3 (path encoding: names with
spaces or `#` in Terraform-managed areas and iterations), 2a-5 (retry), 2a-9 and
2a-10 (stale `_info` after tag changes: the scheduler calls `pr.sync_tags` and
later reads `pr.info.labels`), 2a-11 (prefix match in `check_branch_exists`),
2a-14 (squash and delete-source defaults).

## 8. TODO register (everything deferred, in one place)

**Rule:** this file is the only place for TODOs.  The repository cannot carry
`TODO` / `FIXME` comments: ruff runs with `select = ["ALL"]`, so `FIX002`,
`TD002` and `TD003` reject every one of them (checked), and the source today
contains none (`grep -rn "TODO\|FIXME\|XXX\|HACK\|TBD"` over `src`, `tests`,
`docs` and the top-level files finds nothing).  Do not add `# TODO` comments or
new `# noqa` / `# type: ignore` to park work; add a row here instead, with a
status as in the header of this file.

**Deferral markers that do exist in the code** (the code-side TODOs):

| Marker | Where | What it defers |
|---|---|---|
| `# ruff: ignore[private-member-access]` (19 uses) | `oop/boards/project_boards.py` (7), `oop/core/search.py` (4), `oop/pipelines/project_pipelines.py` (5), `oop/repos/project_repos.py` (3) | Section objects reach into `project._service` (the `AzureDevOpsService`).  A public accessor for the service (or for `oop_api`) would remove all 19 and also serves section 7, item 2. |
| `# ruff: ignore[unused-class-method-argument]` (2 uses) | `raw/pipelines/build.py:169`, `raw/test/test_results.py:92` | `_missing_(cls, value)` hooks of the "unknown value" enums (`BuildRecordType.OTHER`, `TestRunState.OTHER`), which discard the original string.  Keeping it would let callers see what the server sent, and fixes the "unknown run state reads as deleted" finding (section 2b). |
| `# pragma: no cover` (1 use) | `raw/_core.py:418` | The unreachable `return None` after the retry loop.  It goes away when the retry loop is rewritten (section 2a, item 5). |
| `pytest.mark.skip` on every integration test | `tests/integration/conftest.py:21` | Whole-suite skip without `test.json`; relative to the cwd, and it also skips the offline coverage tests (section 5). |
| `# type: ignore[type-arg]` (15 uses) | `tests/oop/test_policy_types.py` | Parametrised policy classes; CLAUDE.md forbids `# type: ignore`, so these should be fixed or documented as a test-only exception. |
| `del x` / `_ = None` placeholders | several integration tests | Unused fixtures kept for signature compatibility (section 5). |

**Index of the TODOs in this file** (so nothing has to be searched for):

| Area | Section | Items |
|---|---|---|
| Housekeeping | 0 | `prek`, then commit in the listed pieces. |
| Live tests that damage data | 1 | rows 1-11, plus the red `test_raw_coverage` (`rglob`). |
| Library bugs | 2a (confirmed), 2b (from reports), 2c (needs ADO) | 14 confirmed, then the lists. |
| Documentation | 3 | fix README / usage.md examples, regenerate quick_reference.md (AGENT.md is done), doc-example checker, CHANGELOG, `pyproject` version and dead paths. |
| Public API | 4 | one export rule for `pyado` and `pyado.raw`, missing `__all__` entries, naming-rule violations, dict APIs, direct `ApiCall` use in OOP. |
| Test quality | 5 | silent-pass tests, weak URL/body assertions, missing direct unit tests, fixtures from real responses. |
| Blocked | 6 | Test Plans licence, audit streams, browser, write-boundary lane, Test Case destroy. |
| ICS consumers | 7 | items 1-9 (retry recipe, public project/team `ApiCall` factories, board models, `iter_approvals` docstring, `close()`, `from_tokens` bearer, `PullRequest.details`, `Iteration.update` dates). |

**Deferred decisions that need an owner, not code:**

* Which rule governs the top-level `pyado` exports: "classes only" (CLAUDE.md)
  or "everything" (about 80 functions are already exported).
* ~~Whether `docs/AGENT.md` is regenerated from the code or deleted.~~ Decided: generated.
* Whether `get_*` list-returning raw functions are renamed to `list_*`
  (breaking) or the naming rule is relaxed.
* Whether to keep supporting `{org}.visualstudio.com` URLs.

## 9. Suggested order

1. Section 0 (commit), then section 1 items 1-4 (they can damage real data).
2. Section 2a, items 1-3, 6, 7 and 9-12 (small, mechanical, each reproduced).
3. Section 3: fix the examples in README and usage.md first (user-visible), then
   regenerate quick_reference.md the same way (AGENT.md is already generated).
4. Section 2c once someone can check the paging behaviour live; do it with one
   shared `_iter_pages` in `_core`.
5. Section 5 and 4 as clean-up.
6. Section 7: document the retry recipe (item 1) and fix the `iter_approvals`
   docstrings (item 4) first; then the public project/team `ApiCall` factories
   (2), typed board / team-settings models (3), `from_tokens` bearer support (6)
   and `PullRequest.details` (7); the rest is optional.
7. Section 8: keep the register current; every new deferral goes there, never into a code comment.
