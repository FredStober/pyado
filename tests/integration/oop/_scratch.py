"""Throwaway resources for live OOP write tests (never touch existing ones)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import time
import uuid
from collections.abc import Generator

from pyado.exceptions import AzureDevOpsError
from pyado.oop import AgentQueue, Pipeline, Project, Repository, WorkItem
from pyado.raw import BuildStatus
from tests.integration.raw._support import console

_YAML = "trigger: none\nsteps:\n  - script: echo hello\n"
_FINISH_WAIT_SECONDS = 120


@contextlib.contextmanager
def scratch_pipeline(
    proj: Project,
    repo: Repository,
    *,
    yaml: str = _YAML,
    queue: AgentQueue | None = None,
) -> Generator[Pipeline]:
    """Create a throwaway YAML pipeline; cancel its builds and delete it on exit.

    The definition is deleted only when every build of it has completed:
    deleting a definition under a running build leaves the build
    ``cancelling`` for 16-85 minutes, so otherwise a leftover is reported.

    Args:
        proj: Project that owns the pipeline.
        repo: Repository that holds the YAML file.
        yaml: Pipeline YAML; a single ``echo`` step by default.
        queue: Agent queue of the definition; the project's first by default.

    Yields:
        The throwaway pipeline.

    Raises:
        RuntimeError: If the repository has no commit to branch from.
    """
    head = next(iter(repo.iter_commits(top=1)), None)
    if head is None:
        msg = "repository has no commits"
        raise RuntimeError(msg)
    suffix = uuid.uuid4().hex[:8]
    branch = f"pyado-it-scratch-{suffix}"
    yaml_path = f"/pyado_it_scratch_{suffix}.yml"
    repo.create_branch(branch, head.sha)
    pipeline: Pipeline | None = None
    try:
        repo.commit_file_upsert(branch, yaml_path, yaml, "pyado-it: scratch yaml")
        pipeline = proj.pipelines.create_pipeline(
            f"pyado-it-scratch-{suffix}",
            repository=repo,
            yaml_path=yaml_path,
            branch=branch,
            queue=queue,
        )
        yield pipeline
    finally:
        finished = True
        if pipeline is not None:
            finished = _cancel_and_wait(pipeline)
            if finished:
                with contextlib.suppress(Exception):
                    pipeline.delete()
            else:
                console.print(
                    f"  LEFTOVER: pipeline {pipeline.id} kept, builds still running"
                )
        if finished:
            with contextlib.suppress(Exception):
                repo.delete_branch(branch)


def _cancel_and_wait(pipeline: Pipeline) -> bool:
    """Cancel all unfinished builds of *pipeline*; return True once all ended."""
    deadline = time.monotonic() + _FINISH_WAIT_SECONDS
    while True:
        open_builds = [
            b for b in pipeline.iter_builds() if b.status != BuildStatus.COMPLETED
        ]
        if not open_builds:
            return True
        if time.monotonic() >= deadline:
            return False
        for build in open_builds:
            with contextlib.suppress(Exception):
                build.cancel()
        time.sleep(3)


@contextlib.contextmanager
def scratch_branch(repo: Repository, head_sha: str, prefix: str) -> Generator[str]:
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
def scratch_work_item(proj: Project) -> Generator[WorkItem]:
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
