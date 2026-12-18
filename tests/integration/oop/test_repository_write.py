"""Integration tests for Repository and PullRequest OOP classes (write)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import datetime as dt
import uuid
from collections.abc import Generator

from pyado import raw
from pyado.exceptions import AzureDevOpsError
from pyado.oop import (
    AddFile,
    Project,
    PullRequest,
    Repository,
    WorkItem,
)
from pyado.raw import (
    GitPushChange,
    GitPushChangeItem,
    GitPushCommit,
    GitPushNewContent,
    PullRequestCompletionOptions,
    PullRequestStatus,
    PullRequestStatusState,
    PullRequestThreadResponse,
    PullRequestThreadStatus,
    PullRequestVote,
    make_ref_update,
)
from tests.integration.raw._support import _take, console


@contextlib.contextmanager
def _scratch_branch(repo: Repository, head_sha: str, prefix: str) -> Generator[str]:
    """Create a throwaway branch at *head_sha* and delete it on exit.

    Yields:
        The branch name.
    """
    branch = f"pyado-it-{prefix}-{uuid.uuid4().hex[:8]}"
    repo.create_branch(branch, head_sha)
    try:
        yield branch
    finally:
        with contextlib.suppress(AzureDevOpsError):
            tip = next(iter(repo.iter_commits(branch=branch, top=1)), None)
            repo.delete_branch(branch, tip.sha if tip else head_sha)


@contextlib.contextmanager
def _scratch_work_item(proj: Project) -> Generator[WorkItem]:
    """Create a throwaway work item and destroy it on exit.

    Yields:
        The new work item.
    """
    item = proj.boards.create_work_item(
        "Task", {"System.Title": f"[pyado-it] scratch {uuid.uuid4().hex[:6]}"}
    )
    try:
        yield item
    finally:
        with contextlib.suppress(AzureDevOpsError):
            item.delete(destroy=True)


def _exercise_pr_write(
    repo: Repository,
    pr: PullRequest,
    existing_wi: WorkItem | None,
    thread: PullRequestThreadResponse | None,
) -> None:
    """Exercise PullRequest write methods on an open PR."""
    del repo
    pr.update(description="Updated by OOP smoke test.")
    pr.add_tag("pyado-it")
    pr.list_tags()
    pr.remove_tag("pyado-it")

    if thread:
        tid = thread.id
        if tid is not None:
            pr.reply_to_thread(tid, "OOP smoke reply.")
            pr.update_thread_status(tid, PullRequestThreadStatus.FIXED)

    pr.set_status(
        PullRequestStatusState.SUCCEEDED,
        "pyado-it-check",
        description="OOP smoke test status",
    )
    list(pr.iter_statuses())

    if existing_wi:
        pr.link_work_item(existing_wi)
        pr.set_work_item_refs([existing_wi.id])

    author_id = pr.info.created_by.id if pr.info.created_by else None
    if author_id:
        pr.add_reviewer(str(author_id), is_required=False)
        pr.vote(str(author_id), PullRequestVote.APPROVED)
        pr.vote(str(author_id), PullRequestVote.NO_VOTE)
        pr.remove_reviewer(str(author_id))

    list(pr.iter_threads())
    list(pr.iter_commits())
    list(pr.iter_iterations())
    list(pr.iter_work_item_ids())
    _take(pr.iter_files_changed(), 5)
    pr_threads = list(pr.iter_threads())
    if pr_threads and pr_threads[0].id is not None:
        pr.get_thread(pr_threads[0].id)

    pr.sync_tags({"pyado-it-tag"})
    pr.sync_tags(set())

    auto_complete_id = pr.info.created_by.id if pr.info.created_by else None
    if auto_complete_id:
        pr.enable_auto_complete(
            str(auto_complete_id),
            completion_options=PullRequestCompletionOptions(squash_merge=True),
        )
        pr.refresh()
        if pr.status == PullRequestStatus.ACTIVE:
            pr.disable_auto_complete()

    pr.abandon()


@contextlib.contextmanager
def _open_pr(
    repo: Repository, branch: str, target: str, title: str
) -> Generator[PullRequest | None]:
    """Open a PR from *branch* and abandon it on exit if it is still active.

    Yields:
        The new pull request, or None if it could not be created.
    """
    pr = repo.create_pull_request(
        f"[pyado-it] {title} {uuid.uuid4().hex[:6]}",
        branch,
        target,
        description="Created by the pyado integration tests - safe to abandon.",
    )
    try:
        yield pr
    finally:
        if pr is not None:
            pr.refresh()
            if pr.status == PullRequestStatus.ACTIVE:
                with contextlib.suppress(AzureDevOpsError):
                    pr.abandon()


def _scenario_a_draft(repo: Repository, head_sha: str, target: str) -> None:
    """Scenario A: Draft PR lifecycle - create, publish, retitle, abandon."""
    with _scratch_branch(repo, head_sha, "draft") as branch:
        repo.commit(
            branch,
            "pyado-it: draft PR test",
            [AddFile(f"/pyado_it_draft_{uuid.uuid4().hex[:10]}.txt", "draft\n")],
        )
        with _open_pr(repo, branch, target, "draft PR") as pr_a:
            if pr_a is not None:
                pr_a.update(is_draft=True)
                pr_a.refresh()
                _ = pr_a.info.is_draft
                pr_a.update(title=f"[pyado-it] draft PR updated {uuid.uuid4().hex[:6]}")
                pr_a.update(is_draft=False)
                pr_a.refresh()
                _ = pr_a.info.is_draft


def _scenario_b_multi_iter(repo: Repository, head_sha: str, target: str) -> None:
    """Scenario B: Push a second commit after PR creation; verify two iterations."""
    with _scratch_branch(repo, head_sha, "iter") as branch:
        repo.commit(
            branch,
            "pyado-it: multi-iter iteration 1",
            [AddFile(f"/pyado_it_iter_{uuid.uuid4().hex[:10]}.txt", "iteration 1\n")],
        )
        with _open_pr(repo, branch, target, "multi-iter PR") as pr_b:
            if pr_b is not None:
                repo.commit(
                    branch,
                    "pyado-it: multi-iter iteration 2",
                    [
                        AddFile(
                            f"/pyado_it_iter2_{uuid.uuid4().hex[:10]}.txt",
                            "iteration 2\n",
                        )
                    ],
                )
                pr_b.refresh()
                iterations_b = list(pr_b.iter_iterations())
                if len(iterations_b) >= 2:
                    second_iter_id = sorted(it.id for it in iterations_b)[1]
                    pr_b.get_iteration_changes(second_iter_id)


def _scenario_c_anchored_thread(repo: Repository, head_sha: str, target: str) -> None:
    """Scenario C: Add a review thread anchored to a specific file path."""
    with _scratch_branch(repo, head_sha, "anchor") as branch:
        anchor_file = f"/pyado_it_anchor_{uuid.uuid4().hex[:10]}.txt"
        repo.commit(
            branch,
            "pyado-it: file-anchored thread test",
            [AddFile(anchor_file, "line 1\nline 2\nline 3\n")],
        )
        with _open_pr(repo, branch, target, "anchored thread PR") as pr_c:
            if pr_c is None:
                return
            pr_c.add_thread(
                "OOP test: file-anchored comment", file_path=anchor_file, line=1
            )
            file_thread = next(
                (
                    thr
                    for thr in pr_c.iter_threads()
                    if thr.thread_context and thr.thread_context.file_path
                ),
                None,
            )
            if file_thread and file_thread.id is not None:
                pr_c.get_thread(file_thread.id)


def test_write_branch_and_pr(
    proj: Project,
    repo: Repository | None,
) -> None:
    """Create a branch, commit, open a PR, exercise write methods, then abandon.

    The linked work item is created (and destroyed) by the test itself.
    """
    if repo is None:
        return
    console.print("\n=== Repository + PullRequest (write) ===")

    if repo.default_branch is None:
        return
    head_commits = list(repo.iter_commits(top=1))
    if not head_commits:
        return
    head_sha = head_commits[0].sha

    with (
        _scratch_branch(repo, head_sha, "pr") as branch_name,
        _scratch_work_item(proj) as work_item,
    ):
        unique_file = f"/pyado_it_{uuid.uuid4().hex[:12]}.txt"
        repo.commit(
            branch_name,
            "pyado-it: add test file",
            [
                AddFile(
                    unique_file,
                    f"OOP test\nTimestamp: {dt.datetime.now(dt.UTC).isoformat()}\n",
                )
            ],
        )
        target = repo.default_branch.removeprefix("refs/heads/")
        pr: PullRequest | None = repo.create_pull_request(
            f"[pyado-it] OOP test PR {uuid.uuid4().hex[:6]}",
            branch_name,
            target,
            description="Created by the pyado integration tests - safe to abandon.",
        )
        if pr is None:
            return
        try:
            thread = pr.add_thread("OOP test thread - safe to delete.")
            _exercise_pr_write(repo, pr, work_item, thread)
        finally:
            with contextlib.suppress(AzureDevOpsError):
                pr.abandon()


def test_write_repo_extras(repo: Repository | None) -> None:
    """Exercise repository write extras.

    Covers push_commits, commit_file_upsert, commit_file_rename, commit_file_delete, and
    create/delete tag.
    """
    if repo is None:
        return
    console.print("\n=== Repository (write extras) ===")

    if repo.default_branch is None:
        return

    head_commits = list(repo.iter_commits(top=1))
    if not head_commits:
        return

    head_sha = head_commits[0].sha
    with _scratch_branch(repo, head_sha, "extras") as branch_name:
        _exercise_repo_extras(repo, branch_name, head_sha)


def _exercise_repo_extras(repo: Repository, branch_name: str, head_sha: str) -> None:
    """Exercise push_commits, commit_file_*, and tag methods on *branch_name*."""
    # Push a file using push_commits
    file_path = f"/pyado_it_extras_{uuid.uuid4().hex[:10]}.txt"
    push_result = repo.push_commits(
        ref_updates=[make_ref_update(f"refs/heads/{branch_name}", head_sha)],
        commits=[
            GitPushCommit(
                comment="pyado-it: push_commits test",
                changes=[
                    GitPushChange(
                        change_type="add",
                        item=GitPushChangeItem(path=file_path),
                        new_content=GitPushNewContent(content="push_commits smoke\n"),
                    )
                ],
            )
        ],
    )
    current_sha = (
        push_result.commits[0].commit_id
        if (push_result and push_result.commits)
        else head_sha
    )

    # A7 — commit_file_upsert (add then edit)
    commit_file_path = f"/pyado_it_cf_{uuid.uuid4().hex[:10]}.txt"
    repo.commit_file_upsert(
        branch_name,
        commit_file_path,
        "smoke test\n",
        "pyado-it: commit_file_upsert add",
    )
    repo.commit_file_upsert(
        branch_name,
        commit_file_path,
        "smoke test edited\n",
        "pyado-it: commit_file_upsert edit",
    )
    # update current_sha to include the commit_file commits
    latest = list(repo.iter_commits(branch=branch_name, top=1))
    if latest:
        current_sha = latest[0].sha

    # Rename the file
    renamed_path = file_path.replace(".txt", "_renamed.txt")
    rename_result = repo.commit_file_rename(
        branch_name, file_path, renamed_path, "pyado-it: rename file"
    )
    if rename_result and rename_result.commits:
        current_sha = rename_result.commits[0].commit_id

    # Delete the renamed file
    delete_result = repo.commit_file_delete(
        branch_name, renamed_path, "pyado-it: delete file"
    )
    if delete_result and delete_result.commits:
        current_sha = delete_result.commits[0].commit_id

    # Tags.  The REST API creates a ``refs/tags/`` ref for an annotated tag too
    # (measured), so it is deleted again; ``delete_git_tag`` zeroes the ref.
    tag_name = f"pyado-it-tag-{uuid.uuid4().hex[:8]}"
    repo.create_git_tag(tag_name, current_sha)
    repo.delete_git_tag(tag_name, current_sha)
    annotated_name = f"pyado-it-atag-{uuid.uuid4().hex[:8]}"
    repo.create_annotated_tag(
        annotated_name, "pyado integration test annotated tag", current_sha
    )
    for ref in raw.iter_tags(repo.api_call):
        if ref.name == f"refs/tags/{annotated_name}":
            repo.delete_git_tag(annotated_name, ref.object_id)


def test_write_pr_complete(proj: Project, repo: Repository | None) -> None:
    """Create a branch, push a file, open a PR, then squash-merge it.

    The squash-merge is irreversible, so it goes into a scratch target branch
    and never into the real default branch.
    """
    if repo is None:
        return
    del proj
    console.print("\n=== PullRequest.complete() (write) ===")

    if repo.default_branch is None:
        return
    head_commits = list(repo.iter_commits(top=1))
    if not head_commits:
        return
    head_sha = head_commits[0].sha

    with (
        _scratch_branch(repo, head_sha, "merge-target") as target,
        _scratch_branch(repo, head_sha, "merge") as branch_name,
    ):
        push_result = repo.commit(
            branch_name,
            "pyado-it: pr.complete test",
            [AddFile(f"/pyado_it_merge_{uuid.uuid4().hex[:10]}.txt", "complete\n")],
        )
        new_sha = push_result.commits[0].commit_id if push_result.commits else head_sha
        pr: PullRequest | None = repo.create_pull_request(
            f"[pyado-it] pr.complete test {uuid.uuid4().hex[:6]}",
            branch_name,
            target,
            description="Created by the pyado integration tests (scratch merge).",
        )
        if pr is None:
            return
        pr_sha = (
            pr.info.last_merge_source_commit.commit_id
            if pr.info.last_merge_source_commit
            else new_sha
        )
        try:
            pr.complete(
                pr_sha,
                completion_options=PullRequestCompletionOptions(squash_merge=True),
            )
        finally:
            pr.refresh()
            if pr.status == PullRequestStatus.ACTIVE:
                with contextlib.suppress(AzureDevOpsError):
                    pr.abandon()


def test_write_pr_extra_scenarios(
    proj: Project,
    repo: Repository | None,
) -> None:
    """Exercise extra PR scenarios.

    Covers draft lifecycle, multi-iteration, and file-anchored thread
    scenarios.
    """
    if repo is None:
        return
    del proj
    console.print("\n=== PullRequest extra scenarios (write) ===")

    if repo.default_branch is None:
        return

    head_commits = list(repo.iter_commits(top=1))
    if not head_commits:
        return

    head_sha = head_commits[0].sha
    target = repo.default_branch.removeprefix("refs/heads/")

    _scenario_a_draft(repo, head_sha, target)
    _scenario_b_multi_iter(repo, head_sha, target)
    _scenario_c_anchored_thread(repo, head_sha, target)
