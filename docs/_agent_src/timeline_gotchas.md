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
    `timeoutInMinutes` + 15 minutes** (measured on agent jobs), not after a
    fixed ~20 minutes.  The
    token is a JWT with two expiries: the top-level `exp` (about 24 h 5 min)
    and a nested `xms_attr.<id>.ado_exp`; the nested one governs.  Measured
    for timeouts of 1/2/5/10/20/40/60 minutes: 16/17/20/25/35/55/75 minutes.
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
    `.../records/{job_id}/feed`.  It renders live in the open pipeline view
    within ~0.2 s and is never stored: a reload or navigation discards it.
    Posting to the task record is accepted (204) but shows up late and in
    batches.

21. **A native task already has its log attached** when it first shows
    `inProgress`; a record you create has none.  For your own records, the
    allocate / attach / append order is not enforced: an append before the
    attach is accepted and kept.  Parallel appends are all kept but their
    order is not preserved.  Appended text renders in the portal after a
    reload, not live.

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
    `##[info]` can appear anywhere.  Carriage returns split the line and
    256-colour ANSI codes are ignored.

27. **After a stage retry the old job and its records are gone from the
    current timeline.**  The retried stage gets new job and task ids; the old
    ones move into a sub-timeline listed in `previous_attempts`.  A writer
    that cached the old job id still gets HTTP 200 but the record lands under
    the swept job and is never shown, so re-resolve the job id for every call.
    Chosen record ids from the earlier attempt can be created again under the
    new job.
