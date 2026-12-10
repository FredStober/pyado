## Gotchas

General behaviour of the library and of ADO (each point was checked against the
code).  Gotchas 11 onwards are the measured timeline facts.

1. **Variable group updates need the project references.**  A
   `VariableGroupUpdateRequest` must carry `variable_group_project_references`
   exactly as read from the GET (`VariableGroupInfo.variable_group_refs`), or ADO
   cannot tell which projects the group belongs to.  The OOP `VariableGroup`
   methods (`set_variable`, `unset_variable`, `update`) do this for you.

2. **Secret variable values come back as `None`.**  You can write a new secret
   value but never read it back, so a read-modify-write of a whole group
   blanks the secrets you did not set again.

3. **Missing files.**  `Repository.get_file_by_branch` / `get_file_by_commit`
   return `""` for an absent file instead of raising; `get_file_bytes_by_*`
   return `None`.  Use `check_file_exists_by_*` to test for presence.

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
