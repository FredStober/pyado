"""Integration tests for the audit log and audit streams (read only)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import Any
from unittest.mock import MagicMock, patch

import requests

from pyado import raw
from tests.integration.raw._support import _read_or_skip, _take, console


def _response(payload: dict[str, Any]) -> MagicMock:
    """Return a canned HTTP response, because the audit API is rate limited."""
    resp = MagicMock(spec=requests.Response)
    resp.raise_for_status.return_value = None
    resp.url = "https://auditservice.dev.azure.com/org/"
    resp.headers = {"Content-Type": "application/json"}
    resp.content = b"{}"
    resp.json.return_value = payload
    return resp


def test_audit_read(org_api_call: raw.ApiCall) -> None:
    """Query a few audit entries and list audit streams."""
    console.print("\n=== AUDIT (read) ===")
    entries = _read_or_skip(
        lambda: _take(raw.iter_audit_log(org_api_call, batch_size=5), 7)
    )
    assert all(e.action_id for e in entries)
    raw.list_audit_streams(org_api_call)


def test_audit_mocked(org_api_call: raw.ApiCall) -> None:
    """Page the audit log and create/iterate a stream against canned responses.

    The audit API is throttled hard (HTTP 429) and creating a stream would
    export the organisation's events to a third party, so these endpoints
    are mocked at the HTTP layer.
    """
    entry = {
        "id": "e1",
        "actionId": "Project.CreateCompleted",
        "timestamp": "2024-01-15T12:00:00Z",
        "data": {},
    }
    stream = {"id": 2, "consumerType": "Splunk"}
    responses = [
        _response(
            {
                "decoratedAuditLogEntries": [entry],
                "continuationToken": None,
                "hasMore": False,
            }
        ),
        _response(stream),
        _response({"count": 1, "value": [stream]}),
    ]
    with patch.object(requests.Session, "request", side_effect=responses):
        entries = raw.list_audit_log(org_api_call, batch_size=1)
        assert [e.id for e in entries] == ["e1"]
        created = raw.post_audit_stream(
            org_api_call,
            raw.AuditStreamCreateRequest(
                consumer_type="Splunk", consumer_inputs={"SplunkUrl": "u"}
            ),
        )
        assert [s.id for s in raw.iter_audit_streams(org_api_call)] == [created.id]
