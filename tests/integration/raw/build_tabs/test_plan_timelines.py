"""Integration tests: timeline record writes, plan timelines and build tags.

Run with ``uv run pytest tests/integration/raw/build_tabs --no-cov``.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import uuid

from pyado import raw
from tests.integration.raw.build_tabs._support import _PREFIX, _suffix


def test_patch_timeline_records_unchanged(
    build_api_call: raw.ApiCall,
    timeline_api_call: raw.ApiCall,
    task_record: raw.BuildRecordInfo,
) -> None:
    """Re-sending an existing record unchanged is accepted and changes nothing."""
    raw.patch_timeline_records(
        timeline_api_call,
        raw.TimelineRecordsUpdatePayload(value=[task_record], count=1),
    )
    after = next(
        r for r in raw.iter_timeline_records(build_api_call) if r.id == task_record.id
    )
    assert after.name == task_record.name
    assert after.result == task_record.result


def test_plan_timelines(plan_api_call: raw.ApiCall, build: raw.BuildDetails) -> None:
    """The root timeline is listed; a created one appears and is readable."""
    assert build.orchestration_plan is not None
    before = {t.id for t in raw.iter_plan_timelines(plan_api_call)}
    assert build.orchestration_plan.plan_id in before
    new_id = uuid.uuid4()
    raw.post_plan_timeline(plan_api_call, new_id)
    after = {t.id for t in raw.iter_plan_timelines(plan_api_call)}
    assert after == before | {new_id}


def test_build_tag_cycle(build_api_call: raw.ApiCall) -> None:
    """put_build_tag / delete_build_tag round trip."""
    tag = f"{_PREFIX}tag-{_suffix()}"
    assert tag in raw.put_build_tag(build_api_call, tag)
    assert tag in raw.list_build_tags(build_api_call)
    assert tag not in raw.delete_build_tag(build_api_call, tag)
    assert tag not in list(raw.iter_build_tags(build_api_call))
