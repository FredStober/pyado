"""Shared fixtures for the build-page integration tests.

One cancelled build is queued per session and shared by every module here.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import time
from collections.abc import Iterator

import pytest

from pyado import raw
from tests.integration.raw._support import console
from tests.integration.raw.build_tabs._support import _PREFIX, _suffix


@pytest.fixture(scope="session")
def build(project_api_call: raw.ApiCall) -> raw.BuildDetails:
    """A freshly queued and cancelled build of the ``onpremise`` definition.

    ADO refuses timeline writes some hours after a build finished, so an old
    build cannot be reused.  A cancelled build ends within seconds, has task
    records and a plan, and its writes are accepted (measured).
    """
    definition = next(
        iter(raw.iter_pipeline_definitions(project_api_call, name_filter="onpremise")),
        None,
    )
    if definition is None:
        pytest.skip(reason="no 'onpremise' pipeline definition")
    queued = raw.post_build(
        project_api_call, raw.BuildQueueRequest(definition_id=definition.id)
    )
    call = raw.get_build_api_call(project_api_call, queued.id)
    time.sleep(3)
    raw.patch_build(call, raw.BuildStatus.CANCELLING)
    deadline = time.monotonic() + 120.0
    details = raw.get_build_details(call)
    while details.status != raw.BuildStatus.COMPLETED:
        assert time.monotonic() < deadline, "build did not finish after cancel"
        time.sleep(3)
        details = raw.get_build_details(call)
    console.print(f"  target build #{details.id}")
    assert details.orchestration_plan is not None
    return details


@pytest.fixture(scope="session")
def build_api_call(
    project_api_call: raw.ApiCall, build: raw.BuildDetails
) -> raw.ApiCall:
    """Build-level call of the target build."""
    return raw.get_build_api_call(project_api_call, build.id)


@pytest.fixture(scope="session")
def project_id_api_call(
    org_api_call: raw.ApiCall, token: str, org_url: str, project_name: str
) -> raw.ApiCall:
    """Project call addressed by project *id*.

    The ``distributedtask`` routes answer an empty HTTP 400 when the URL has
    the project *name*; only the id works (measured).
    """
    project = raw.get_project(org_api_call, project_name)
    return raw.ApiCall(
        session=raw.get_session(pat=token), url=f"{org_url}/{project.id}/_apis"
    )


@pytest.fixture(scope="session")
def plan_api_call(
    project_id_api_call: raw.ApiCall, build: raw.BuildDetails
) -> raw.ApiCall:
    """Plan-level call of the target build."""
    assert build.orchestration_plan is not None
    return raw.get_plan_api_call(
        project_id_api_call, "build", build.orchestration_plan.plan_id
    )


@pytest.fixture(scope="session")
def timeline_api_call(
    project_id_api_call: raw.ApiCall, build: raw.BuildDetails
) -> raw.ApiCall:
    """Root-timeline call (the root timeline id equals the plan id)."""
    assert build.orchestration_plan is not None
    plan_id = build.orchestration_plan.plan_id
    return raw.get_timeline_api_call(project_id_api_call, "build", plan_id, plan_id)


@pytest.fixture(scope="session")
def task_record(build_api_call: raw.ApiCall) -> raw.BuildRecordInfo:
    """An existing Task record of the target build."""
    for record in raw.iter_timeline_records(build_api_call):
        if record.type_name == raw.BuildRecordType.TASK:
            return record
    pytest.skip(reason="the target build has no task record")


@pytest.fixture(scope="session")
def container_id(project_api_call: raw.ApiCall, build: raw.BuildDetails) -> int:
    """Id of the build's own container (``BUILD_<id>``), found without an artifact.

    Returns:
        The container id.
    """
    found = raw.get_build_container_id(project_api_call, build.id)
    assert found is not None
    return found


@pytest.fixture
def test_run(
    project_api_call: raw.ApiCall, build: raw.BuildDetails
) -> Iterator[raw.TestRunInfo]:
    """A fresh in-progress test run, deleted afterwards.

    Yields:
        The created run.
    """
    run = raw.post_test_run(
        project_api_call,
        raw.TestRunCreate(
            name=f"{_PREFIX}run-{_suffix()}",
            build={"id": build.id},
            state=raw.TestRunState.IN_PROGRESS,
        ),
    )
    try:
        yield run
    finally:
        raw.delete_test_run(project_api_call, run.id)
