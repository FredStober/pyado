"""Integration tests for Pipeline OOP class (write), on a throwaway pipeline."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import pytest

from pyado.oop import Project, Repository
from pyado.raw import PipelineResourceType
from tests.integration.oop._scratch import scratch_pipeline
from tests.integration.raw._support import console


def test_write_pipeline_extras(proj: Project, repo: Repository | None) -> None:
    """Exercise pipeline write methods on a pipeline created by the test.

    Covers start_run, cancel_run, start_build, cancel, retry and
    authorize_resource.  The scratch pipeline is deleted afterwards, so the
    permission grant disappears with it.
    """
    console.print("\n=== Pipeline (write extras) ===")
    if repo is None or repo.default_branch is None:
        pytest.skip(reason="no repository with a default branch")
    with scratch_pipeline(proj, repo) as pipeline:
        started = pipeline.start_run()
        pipeline.cancel_run(started.id)

        started_build = proj.pipelines.start_build(pipeline.id)
        started_build.cancel()
        started_build.cancel_run()
        retried = started_build.retry()
        if retried is not None:
            retried.cancel()

        # ADO addresses repository resources as "<projectId>.<repoId>".
        pipeline.authorize_resource(
            PipelineResourceType.REPOSITORY,
            f"{proj.id}.{repo.id}",
            authorized=True,
        )
