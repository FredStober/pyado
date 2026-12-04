"""Integration tests for pipeline trigger (write) endpoints."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import time

import pytest

from pyado import raw
from pyado.oop import Project, Repository
from tests.integration.oop._scratch import scratch_pipeline
from tests.integration.raw._support import _take, console


def test_pipeline_run(
    project_api_call: raw.ApiCall,
    proj: Project,
    repo: Repository | None,
) -> None:
    """Trigger runs of a throwaway pipeline, poll for state, then cancel them."""
    console.print("\n=== PIPELINE TRIGGER (write) ===")

    # NOTE: post_job_feed, post_job_logs, post_job_event and
    # patch_timeline_records require SYSTEM_ACCESSTOKEN, which is only
    # available inside an ADO agent. They are tested exclusively in the
    # onpremise-pipeline section.
    if repo is None or repo.default_branch is None:
        pytest.skip(reason="no repository with a default branch")

    with scratch_pipeline(proj, repo) as pipeline:
        # raw.post_build (build queue API), then cancel it
        started_build = raw.post_build(
            project_api_call, raw.BuildQueueRequest(definition_id=pipeline.id)
        )
        started_api = raw.get_build_api_call(project_api_call, started_build.id)
        raw.patch_build(started_api, raw.BuildStatus.CANCELLING)

        triggered = raw.post_pipeline_run(project_api_call, pipeline.id)
        run_id: int = triggered.id
        build_api_call = raw.get_build_api_call(project_api_call, run_id)

        # Poll until not "unknown", timeout 60 s
        deadline = time.monotonic() + 60.0
        while time.monotonic() < deadline:
            poll_info = raw.get_pipeline_run(project_api_call, pipeline.id, run_id)
            if poll_info and poll_info.state != raw.PipelineRunState.UNKNOWN:
                break
            time.sleep(3)

        raw.get_build_details(build_api_call)
        _take(raw.iter_timeline_records(build_api_call), 20)

        # ---- patch_build ----
        raw.patch_build(build_api_call, raw.BuildStatus.CANCELLING)
