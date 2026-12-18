"""Integration tests: test runs, results and attachments (Tests tab).

Run with ``uv run pytest tests/integration/raw/build_tabs --no-cov``.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import pytest

from pyado import raw
from tests.integration.raw.build_tabs._support import _PREFIX, _suffix


def test_run_lifecycle(
    project_api_call: raw.ApiCall,
    build: raw.BuildDetails,
    test_run: raw.TestRunInfo,
) -> None:
    """Create, read, list and complete a run."""
    assert raw.get_test_run(project_api_call, test_run.id).name == test_run.name
    assert test_run.id in {
        r.id for r in raw.list_build_test_runs(project_api_call, build.id)
    }
    assert test_run.id in {
        r.id for r in raw.iter_build_test_runs(project_api_call, build.id)
    }
    closed = raw.patch_test_run(
        project_api_call,
        test_run.id,
        raw.TestRunUpdate(state=raw.TestRunState.COMPLETED, comment="done"),
    )
    assert closed.id == test_run.id
    assert raw.get_test_run(project_api_call, test_run.id).state == (
        raw.TestRunState.COMPLETED
    )


def test_run_created_completed_is_rejected() -> None:
    """The model refuses state=Completed before a request is sent."""
    with pytest.raises(ValueError, match="state"):
        raw.TestRunCreate(
            name="x",
            build={"id": 1},
            state=raw.TestRunState.COMPLETED,
        )


def test_results_roundtrip(
    project_api_call: raw.ApiCall, test_run: raw.TestRunInfo
) -> None:
    """Post results with all outcomes, read them back, then patch one."""
    outcomes = [raw.TestOutcome.PASSED, raw.TestOutcome.FAILED]
    created = raw.post_test_results(
        project_api_call,
        test_run.id,
        [
            raw.TestResultCreate(
                test_case_title=f"case {index}",
                automated_test_name=f"{_PREFIX}case.{index}",
                test_case={"name": f"case {index}"},
                outcome=outcome,
                comment="comment" if outcome == raw.TestOutcome.FAILED else None,
                error_message="boom" if outcome == raw.TestOutcome.FAILED else None,
                stack_trace="at x" if outcome == raw.TestOutcome.FAILED else None,
                computer_name="pyado-host",
            )
            for index, outcome in enumerate(outcomes)
        ],
    )
    assert len(created) == len(outcomes)

    listed = raw.list_test_results(project_api_call, test_run.id)
    assert {r.id for r in listed} == {r.id for r in created}
    assert [r.id for r in raw.iter_test_results(project_api_call, test_run.id)] == [
        r.id for r in listed
    ]
    assert (
        len(list(raw.iter_test_results(project_api_call, test_run.id, page_size=1)))
        == 2
    )

    failed = next(r for r in listed if r.outcome == "Failed")
    detail = raw.get_test_result(project_api_call, test_run.id, failed.id)
    assert detail.error_message == "boom"
    assert detail.stack_trace == "at x"
    assert detail.computer_name == "pyado-host"

    raw.patch_test_results(
        project_api_call,
        test_run.id,
        [raw.TestResultUpdate(id=failed.id, comment="patched")],
    )
    assert (
        raw.get_test_result(project_api_call, test_run.id, failed.id).comment
        == "patched"
    )


def test_result_and_run_attachments(
    project_api_call: raw.ApiCall, test_run: raw.TestRunInfo
) -> None:
    """Binary attachments come back byte for byte for a result and for a run."""
    [ref] = raw.post_test_results(
        project_api_call,
        test_run.id,
        [
            raw.TestResultCreate(
                test_case_title="att",
                automated_test_name=f"{_PREFIX}att",
                test_case={"name": "att"},
                outcome=raw.TestOutcome.PASSED,
            )
        ],
    )
    payload = bytes([0, 1, 2, 0xFF, 0xFE, 0]) + "ä€".encode()

    result_att = raw.post_test_result_attachment(
        project_api_call,
        test_run.id,
        ref.id,
        raw.make_attachment_request("result.bin", payload),
    )
    run_att = raw.post_test_run_attachment(
        project_api_call,
        test_run.id,
        raw.make_attachment_request("run.bin", payload),
    )

    result_files = list(
        raw.iter_test_result_attachments(project_api_call, test_run.id, ref.id)
    )
    run_files = list(raw.iter_test_run_attachments(project_api_call, test_run.id))
    assert "result.bin" in {a.file_name for a in result_files}
    assert "run.bin" in {a.file_name for a in run_files}
    assert (
        raw.get_test_attachment_bytes(
            project_api_call, test_run.id, result_att, result_id=ref.id
        )
        == payload
    )
    assert (
        raw.get_test_attachment_bytes(project_api_call, test_run.id, run_att) == payload
    )


def test_deleted_run_is_gone(
    project_api_call: raw.ApiCall, build: raw.BuildDetails
) -> None:
    """delete_test_run removes the run; the build listing still shows state 255."""
    run = raw.post_test_run(
        project_api_call,
        raw.TestRunCreate(
            name=f"{_PREFIX}delete-{_suffix()}",
            build={"id": build.id},
        ),
    )
    raw.delete_test_run(project_api_call, run.id)
    leftover = [
        r
        for r in raw.list_build_test_runs(project_api_call, build.id)
        if r.id == run.id
    ]
    assert all(r.state == raw.TestRunState.DELETED for r in leftover)
    with pytest.raises(raw.AzureDevOpsHttpError):
        raw.get_test_run(project_api_call, run.id)
