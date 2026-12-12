# Pull requests

Create, review, vote on and complete pull requests.

A pull request is always in one of three states (`PullRequestStatus`). Reviewers
vote and comment while it is `active`; `complete()` or `abandon()` ends the
review.

```mermaid
stateDiagram-v2
    [*] --> active: create_pull_request
    active --> completed: complete()
    active --> abandoned: abandon()
```

Reviewer votes are `PullRequestVote` values:

| Vote | Value |
| --- | --- |
| `APPROVED` | 10 |
| `APPROVED_WITH_SUGGESTIONS` | 5 |
| `NO_VOTE` | 0 |
| `WAITING_FOR_AUTHOR` | -5 |
| `REJECTED` | -10 |

Thread statuses (`PullRequestThreadStatus`) are `active`, `byDesign`, `closed`,
`fixed`, `pending`, `unknown` and `wontFix`. Status check states
(`PullRequestStatusState`) are `error`, `failed`, `notApplicable`, `notSet`,
`pending` and `succeeded`.

## Pull Request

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

## Raw API

The functions below are the lower-level `pyado.raw` layer, for anything the objects above do not cover.

### Pull requests

#### Scoped API calls

:::{note}
Most PR functions take either a project-level `ApiCall` or a PR-level one.
Derive the PR-level call once and reuse it.
:::

```python
import uuid
from pyado.raw import RepositoryId, get_repository_api_call, get_pull_request_api_call

repo_id: RepositoryId = uuid.UUID("<repository-uuid>")
repo_api = get_repository_api_call(api, repo_id)
pr_api = get_pull_request_api_call(api, repo_id, pr_id=42)
```

#### Listing PRs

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

#### Creating and updating PRs

`post_pull_request` creates a PR from a `PullRequestCreateRequest` model.
:::{important}
In the raw layer, branch names must use the full `"refs/heads/..."` format.
:::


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

:::{tip}
**OOP shortcut:** `repo.create_pull_request(title=..., source_branch="feature/telemetry", target_branch="main")`
normalises branch names automatically and accepts plain `"feature/telemetry"` syntax.
:::

#### Work items linked to a PR

```python
from pyado.raw import iter_pull_request_work_item_ids, list_pull_request_work_item_ids

for wi_id in iter_pull_request_work_item_ids(pr_api):
    print(wi_id)
ids = list_pull_request_work_item_ids(pr_api)  # list variant
```

#### Labels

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

#### Review threads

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

#### Iterations

:::{note}
An iteration is created every time commits are pushed to the PR source branch.
Iterations are useful for diffing exactly what changed since the last review.
:::

```python
from pyado.raw import iter_pull_request_iterations, list_pull_request_iterations

for iteration in iter_pull_request_iterations(pr_api):
    print(iteration.id, iteration.source_ref_commit)
iterations = list_pull_request_iterations(pr_api)  # list variant
```

#### Reviewers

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

#### Status checks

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

#### Fetching full PR details

`get_pull_request_details` returns the complete `PullRequestResponse` model for an
existing PR, including merge status, completion options, and linked commits:

```python
from pyado.raw import get_pull_request_details

pr = get_pull_request_details(pr_api)
print(pr.merge_status, pr.last_merge_source_commit)
```
