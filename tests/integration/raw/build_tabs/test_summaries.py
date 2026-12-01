"""Integration tests: task summaries (Extensions tab) and record attachments.

Run with ``uv run pytest tests/integration/raw/build_tabs --no-cov``.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from pyado import raw
from tests.integration.raw.build_tabs._support import _PREFIX, _suffix


def test_record_summaries(
    project_api_call: raw.ApiCall,
    build: raw.BuildDetails,
    timeline_api_call: raw.ApiCall,
    task_record: raw.BuildRecordInfo,
) -> None:
    """Several summaries: names are separate, a repeated name is replaced.

    A summary is identified by record + name (measured), so the same name on a
    second record is a second summary and its ``record_id`` tells them apart.
    """
    suffix = _suffix()
    first, second, shared = (
        f"{_PREFIX}one-{suffix}.md",
        f"{_PREFIX}two-{suffix}.md",
        f"{_PREFIX}shared-{suffix}.md",
    )
    job_id = str(task_record.parent_id)
    stored = raw.put_record_summaries(
        timeline_api_call,
        str(task_record.id),
        {first: "# one\n", second: b"# two\n", shared: "on the task"},
    )
    assert [a.name for a in stored] == [first, second, shared]
    raw.put_record_summaries(
        timeline_api_call, str(task_record.id), {first: "# replaced\n"}
    )
    raw.put_record_summaries(timeline_api_call, job_id, {shared: "on the job"})

    mine = [
        a
        for a in raw.iter_build_summaries(project_api_call, build.id)
        if a.name in {first, second, shared}
    ]
    by_name = sorted(a.name for a in mine)
    assert by_name == sorted([first, second, shared, shared])
    assert {a.record_id for a in mine if a.name == shared} == {
        str(task_record.id),
        job_id,
    }
    replaced = next(a for a in mine if a.name == first)
    assert replaced.href is not None
    assert (
        project_api_call.session.get(replaced.href, timeout=30).text == "# replaced\n"
    )


def test_record_attachment_of_custom_type(
    project_api_call: raw.ApiCall,
    build: raw.BuildDetails,
    timeline_api_call: raw.ApiCall,
    task_record: raw.BuildRecordInfo,
) -> None:
    """A custom-typed attachment is listed under its type and not as a summary."""
    attachment_type = f"{_PREFIX}type-{_suffix()}"
    name = f"{_PREFIX}custom.txt"
    raw.put_record_attachment(
        timeline_api_call, str(task_record.id), attachment_type, name, b"custom"
    )
    listed = list(
        raw.iter_build_attachments(project_api_call, build.id, attachment_type)
    )
    assert [a.name for a in listed] == [name]
    summaries = {
        a.name
        for a in raw.iter_build_attachments(
            project_api_call, build.id, raw.SUMMARY_ATTACHMENT_TYPE
        )
    }
    assert name not in summaries
