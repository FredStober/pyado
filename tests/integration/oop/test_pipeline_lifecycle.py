"""Integration test: create, preview, plan timelines and delete a YAML pipeline."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import time
import uuid

import pytest

from pyado.oop import Project, Repository
from pyado.raw import BuildStatus
from tests.integration.raw._support import console

_YAML = "trigger: none\nsteps:\n  - script: echo hello\n"
_CANCEL_WAIT_SECONDS = 120


def test_pipeline_lifecycle(proj: Project, repo: Repository | None) -> None:
    """Create a throwaway pipeline from YAML, preview it, run it and clean up.

    The definition is deleted only after its build has finished, because
    deleting a definition under a running build leaves the build
    ``cancelling`` for 16-85 minutes.
    """
    console.print("\n=== Pipeline lifecycle ===")
    if repo is None or repo.default_branch is None:
        pytest.skip(reason="no repository with a default branch")
    head = next(iter(repo.iter_commits(top=1)), None)
    if head is None:
        pytest.skip(reason="no head")

    suffix = uuid.uuid4().hex[:8]
    branch = f"pyado-it-lifecycle-{suffix}"
    yaml_path = f"/pyado_it_lifecycle_{suffix}.yml"
    repo.create_branch(branch, head.sha)
    pipeline = None
    build = None
    try:
        repo.commit_file_upsert(branch, yaml_path, _YAML, "pyado-it: lifecycle yaml")
        pipeline = proj.pipelines.create_pipeline(
            f"pyado-it-lifecycle-{suffix}",
            repository=repo,
            yaml_path=yaml_path,
            branch=branch,
        )
        assert "echo hello" in pipeline.preview(branch=branch)

        build = proj.pipelines.start_build(pipeline.id, source_branch=branch)
        build.cancel()
        deadline = time.monotonic() + _CANCEL_WAIT_SECONDS
        while time.monotonic() < deadline:
            build.refresh()
            if build.status == BuildStatus.COMPLETED:
                break
            time.sleep(3)
        assert build.status == BuildStatus.COMPLETED

        build.list_leases()
        build.list_plan_timelines()
        build.add_plan_timeline()
        build.delete(remove_leases=True)
        assert build.deleted
    finally:
        if pipeline is not None:
            # Deleting a definition under a running build leaves the build
            # ``cancelling`` for 16-85 minutes: only delete once it finished.
            if build is None or build.status == BuildStatus.COMPLETED:
                with contextlib.suppress(Exception):
                    pipeline.delete()
            else:
                console.print(
                    f"  LEFTOVER: pipeline {pipeline.id} not deleted, "
                    f"build {build.id} is {build.status}"
                )
        with contextlib.suppress(Exception):
            repo.delete_branch(branch)
