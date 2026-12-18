"""Integration tests for routes that only exist as ``7.2-preview``."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib
from functools import partial

import pytest

from pyado import raw
from pyado.exceptions import AzureDevOpsError
from tests.integration.raw._support import _read_or_skip, console


def test_agent_pool_permissions(org_api_call: raw.ApiCall) -> None:
    """Ask whether the PAT has view permission (1) on the first agent pool."""
    console.print("\n=== AGENT POOL PERMISSIONS (read, 7.2-preview.1) ===")
    pools = _read_or_skip(lambda: raw.list_agent_pools(org_api_call))
    if not pools:
        pytest.skip(reason="no agent pool")
    result = _read_or_skip(
        lambda: raw.has_agent_pool_permissions(org_api_call, pools[0].id, 1)
    )
    assert isinstance(result, bool)


def test_delete_work_item_attachment(project_api_call: raw.ApiCall) -> None:
    """Upload a throwaway attachment, then delete the blob."""
    console.print("\n=== WORK ITEM ATTACHMENT DELETE (7.2-preview.4) ===")
    ref = raw.post_work_item_attachment_upload(
        project_api_call, "pyado-it-delete.txt", b"x"
    )
    destroyed = None
    try:
        destroyed = raw.delete_work_item_attachment(project_api_call, ref.id)
    finally:
        if destroyed is None:
            with contextlib.suppress(AzureDevOpsError):
                raw.delete_work_item_attachment(project_api_call, ref.id)
    assert destroyed.attachment is not None
    assert destroyed.attachment.id == ref.id


def test_stage_timeline_records(
    project_api_call: raw.ApiCall,
    builds_read: tuple[list[raw.PipelineDefinitionInfo], list[raw.BuildDetails]],
) -> None:
    """Read the records of one stage of a finished build (7.2-preview.1)."""
    console.print("\n=== BUILD STAGE TIMELINE (read, 7.2-preview.1) ===")
    _, builds = builds_read
    for build in builds:
        build_call = raw.get_build_api_call(project_api_call, build.id)
        records = _read_or_skip(partial(raw.list_timeline_records, build_call))
        stage = next(
            (
                r
                for r in records
                if r.type_name == raw.BuildRecordType.STAGE and r.identifier
            ),
            None,
        )
        if stage is None:
            continue
        if build.orchestration_plan is None:
            continue
        staged = list(
            raw.iter_build_stage_timeline_records(
                build_call, build.orchestration_plan.plan_id, stage.identifier or ""
            )
        )
        assert any(r.id == stage.id for r in staged)
        return
    pytest.skip(reason="no build with a stage record")
