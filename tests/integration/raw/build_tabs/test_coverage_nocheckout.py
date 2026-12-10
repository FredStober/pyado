"""Experiment: does the Files tab fill without ``checkout: self``?

Run with ``uv run pytest --no-cov -o log_cli=true -o log_cli_level=INFO`` on this
file.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
import logging
import time

import pytest

from pyado import raw
from pyado.exceptions import AzureDevOpsError
from tests.integration.raw.build_tabs._support import _PREFIX, _suffix

_LOGGER = logging.getLogger(__name__)
_PIPELINE = """
trigger: none
pr: none
pool: {vmImage: ubuntu-latest}
steps:
- checkout: none
- script: sleep 45
  displayName: hold
"""
_CHECKOUT = "/home/runner/work/1/s"
_CODEBUILD = "/codebuild/output/src123/src/git-codecommit/build"
_FILES = ("src/shop/cart.py", "src/shop/pricing.py")


def _cancel_and_wait(project_api_call: raw.ApiCall, build_id: raw.BuildId) -> None:
    build_call = raw.get_build_api_call(project_api_call, build_id)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        if raw.get_build_details(build_call).status == raw.BuildStatus.COMPLETED:
            return
        with contextlib.suppress(AzureDevOpsError):
            raw.patch_build(build_call, raw.BuildStatus.CANCELLING)
        time.sleep(4)


@pytest.mark.parametrize("prefix", [_CHECKOUT, _CODEBUILD], ids=["agent", "codebuild"])
def test_files_tab_without_checkout(
    project_api_call: raw.ApiCall,
    project_id_api_call: raw.ApiCall,
    prefix: str,
) -> None:
    """Post coverage to a ``checkout: none`` build and log the Files tab summary."""
    repo = next(
        (
            r
            for r in raw.iter_repository_details(project_api_call)
            if r.name == "onpremise"
        ),
        None,
    )
    definition = next(
        iter(raw.iter_pipeline_definitions(project_api_call, name_filter="onpremise")),
        None,
    )
    if repo is None or definition is None:
        pytest.skip(reason="no 'onpremise' repository / pipeline")
    repo_call = raw.get_repository_api_call(project_api_call, repo.id)
    queued: raw.BuildDetails | None = None
    branch = f"{_PREFIX}nocheckout-{_suffix()}"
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
                    comment="pyado integration test: coverage without checkout",
                    changes=[
                        raw.GitPushChange(
                            change_type=raw.GitChangeType.ADD,
                            item=raw.GitPushChangeItem(path=f"/{path}"),
                            new_content=raw.GitPushNewContent(content=content),
                        )
                        for path, content in {
                            "azure-pipelines.yml": _PIPELINE,
                            _FILES[0]: "def add(a, b):\n    return a + b\n",
                            _FILES[1]: "def price(x):\n    return x\n",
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
                    file_path=f"{prefix}/{_FILES[0]}",
                    line_coverage_status={"1": "covered", "2": "covered"},
                ),
                raw.FileCoverage(
                    file_path=f"{prefix}/{_FILES[1]}",
                    line_coverage_status={"1": "covered", "2": "notCovered"},
                ),
            ],
        )
        deadline = time.monotonic() + 300
        final = raw.get_code_coverage(project_api_call, queued.id)
        while final.status != "finalized":
            assert time.monotonic() < deadline, f"never finalised: {final.status}"
            time.sleep(4)
            final = raw.get_code_coverage(project_api_call, queued.id)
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
        _LOGGER.info(
            "RESULT prefix=%s build=%s status=%s summary=%s",
            prefix,
            queued.id,
            final.status,
            summary,
        )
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
