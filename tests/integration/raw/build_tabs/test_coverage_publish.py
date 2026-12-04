"""Integration tests: coverage figures published without the task.

Run with ``uv run pytest tests/integration/raw/build_tabs --no-cov``.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import time

import pytest

from pyado import raw
from pyado.exceptions import AzureDevOpsError
from tests.integration.raw.build_tabs._support import _PREFIX, _suffix

_HOLD_PIPELINE = """
trigger: none
pr: none
pool: {vmImage: ubuntu-latest}
steps:
- checkout: self
- script: sleep 45
  displayName: hold
"""


_SOURCES = {
    "src/shop/cart.py": "def add(a, b):\n    return a + b\n",
    "src/shop/pricing.py": "def price(x):\n    return x\n",
}


_CHECKOUT = "/home/runner/work/1/s"


def _cancel_and_wait(project_api_call: raw.ApiCall, build_id: raw.BuildId) -> None:
    """Cancel *build_id* and wait (bounded) until it has completed."""
    build_call = raw.get_build_api_call(project_api_call, build_id)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        if raw.get_build_details(build_call).status == raw.BuildStatus.COMPLETED:
            return
        with contextlib.suppress(AzureDevOpsError):
            raw.patch_build(build_call, raw.BuildStatus.CANCELLING)
        time.sleep(4)


def test_publish_code_coverage_without_the_task(
    project_api_call: raw.ApiCall,
    project_id_api_call: raw.ApiCall,
) -> None:
    """Write coverage from outside while an agent job runs; the service finalises it.

    Needs a build that really runs an agent job (a cancelled build is never
    finalised), so this pushes a throwaway branch with a 45 s job.
    """
    repo = next(
        (
            r
            for r in raw.iter_repository_details(project_api_call)
            if r.name == "onpremise"
        ),
        None,
    )
    if repo is None:
        pytest.skip(reason="no 'onpremise' repository")
    definition = next(
        iter(raw.iter_pipeline_definitions(project_api_call, name_filter="onpremise")),
        None,
    )
    if definition is None:
        pytest.skip(reason="no 'onpremise' pipeline definition")
    repo_call = raw.get_repository_api_call(project_api_call, repo.id)
    queued: raw.BuildDetails | None = None
    branch = f"{_PREFIX}cov-{_suffix()}"
    raw.post_push(
        repo_call,
        raw.GitPushRequest(
            ref_updates=[
                raw.GitPushRefUpdate(
                    name=f"refs/heads/{branch}", old_object_id=raw.ZERO_SHA
                )
            ],
            commits=[
                raw.GitPushCommit(
                    comment="pyado integration test: coverage",
                    changes=[
                        raw.GitPushChange(
                            change_type=raw.GitChangeType.ADD,
                            item=raw.GitPushChangeItem(path=f"/{path}"),
                            new_content=raw.GitPushNewContent(content=content),
                        )
                        for path, content in {
                            "azure-pipelines.yml": _HOLD_PIPELINE,
                            **_SOURCES,
                        }.items()
                    ],
                )
            ],
        ),
    )
    try:
        queued = raw.post_build(
            project_api_call,
            raw.BuildQueueRequest(
                definition_id=definition.id, source_branch=f"refs/heads/{branch}"
            ),
        )
        build_call = raw.get_build_api_call(project_api_call, queued.id)
        deadline = time.monotonic() + 240
        while not any(
            r.name == "hold" and r.state == raw.BuildRecordState.IN_PROGRESS
            for r in raw.iter_timeline_records(build_call)
        ):
            assert time.monotonic() < deadline, "the agent job never started"
            time.sleep(4)

        raw.publish_code_coverage(
            project_id_api_call,
            queued.id,
            [
                raw.FileCoverage(
                    file_path=f"{_CHECKOUT}/src/shop/cart.py",
                    line_coverage_status={"1": "covered", "2": "covered"},
                ),
                raw.FileCoverage(
                    file_path=f"{_CHECKOUT}/src/shop/pricing.py",
                    line_coverage_status={"1": "covered", "2": "notCovered"},
                ),
            ],
        )
        during = raw.get_code_coverage(project_api_call, queued.id)
        assert [
            (s.covered, s.total) for d in during.coverage_data for s in d.coverage_stats
        ] == [(3, 4)]

        deadline = time.monotonic() + 300
        final = during
        while final.status != "finalized":
            assert time.monotonic() < deadline, f"never finalised: {final.status}"
            time.sleep(4)
            final = raw.get_code_coverage(project_api_call, queued.id)
        stats = [s for d in final.coverage_data for s in d.coverage_stats]
        assert [(s.label, s.covered, s.total) for s in stats] == [("Lines", 3, 4)]
        # the Files tab reads the coverage service, which maps the paths to the checkout
        org, project = project_id_api_call.url.unicode_string().split("/")[3:5]
        url = f"https://vstmr.dev.azure.com/{org}/{project}/_apis/coverage/summary"
        deadline = time.monotonic() + 120
        while True:
            summary = project_id_api_call.session.get(
                url,
                params={
                    "pipelineRunId": str(queued.id),
                    "api-version": "6.0-preview.1",
                },
                timeout=60,
            ).json()
            if summary.get("summary") or time.monotonic() > deadline:
                break
            time.sleep(5)
        assert summary.get("summary") == {"covered": 3, "notCovered": 1}, summary
    finally:
        if queued is not None:
            _cancel_and_wait(project_api_call, queued.id)
        head = next(
            raw.iter_refs(repo_call, raw.GitRefFilter(name_filter=f"heads/{branch}")),
            None,
        )
        if head is not None:
            raw.post_repository_refs(
                repo_call,
                [
                    raw.GitRefUpdate(
                        name=head.name,
                        new_object_id=raw.ZERO_SHA,
                        old_object_id=head.object_id,
                    )
                ],
            )


def test_coverage_figures_and_files(
    project_id_api_call: raw.ApiCall, build: raw.BuildDetails
) -> None:
    """The figures and the per-file data are accepted by the coverage service."""
    results = raw.get_test_results_api_call(project_id_api_call)
    assert results.url.host == "vstmr.dev.azure.com"
    raw.post_code_coverage(
        results,
        build.id,
        [raw.CodeCoverageStats(label="line", position=4, total=2, covered=1)],
    )
    blob = raw.post_file_coverage(
        results,
        build.id,
        [
            raw.FileCoverage(
                file_path=f"{_CHECKOUT}/src/shop/cart.py",
                line_coverage_status={"1": "covered", "2": "notCovered"},
            )
        ],
    )
    assert blob.endswith(".cjson")
