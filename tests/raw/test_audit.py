"""Tests for pyado.raw.core.audit — raw layer."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import requests

from pyado.raw import (
    ApiCall,
    AuditStreamCreateRequest,
    list_audit_log,
    list_audit_streams,
    post_audit_stream,
)
from tests.conftest import _make_mock_response

_ENTRY = {
    "id": "e1",
    "actionId": "Project.CreateCompleted",
    "timestamp": "2024-01-15T12:00:00Z",
    "data": {"ProjectName": "p"},
    "other": 1,
}


def _page(entries: list[dict[str, Any]], *, has_more: bool, cont: str | None) -> object:
    resp = _make_mock_response(
        {
            "decoratedAuditLogEntries": entries,
            "continuationToken": cont,
            "hasMore": has_more,
        }
    )
    resp.headers = {}
    return resp


class TestAuditLog:
    @staticmethod
    def test_actor_upn_is_read_from_actorupn_key(api_call: ApiCall) -> None:
        """ADO spells the key ``actorUPN`` (all capitals), not ``actorUpn``."""
        entry = {**_ENTRY, "actorUPN": "jane@example.com", "actorDisplayName": "Jane"}
        with patch.object(
            requests.Session,
            "request",
            return_value=_page([entry], has_more=False, cont=None),
        ):
            [result] = list_audit_log(
                api_call,
                start_time=datetime(2024, 1, 1, tzinfo=UTC),
                end_time=datetime(2024, 2, 1, tzinfo=UTC),
            )
        assert result.actor_upn == "jane@example.com"
        assert result.actor_display_name == "Jane"

    @staticmethod
    def test_pages_until_no_more(api_call: ApiCall) -> None:
        pages = [
            _page([_ENTRY], has_more=True, cont="t1"),
            _page([{**_ENTRY, "id": "e2"}], has_more=False, cont="t2"),
        ]
        with patch.object(requests.Session, "request", side_effect=pages) as req:
            entries = list_audit_log(
                api_call,
                start_time=datetime(2024, 1, 1, tzinfo=UTC),
                end_time=datetime(2024, 2, 1, tzinfo=UTC),
                batch_size=1,
                skip_aggregation=True,
            )
        assert [e.id for e in entries] == ["e1", "e2"]
        assert entries[0].data == {"ProjectName": "p"}
        kwargs = req.call_args.kwargs
        assert kwargs["url"] == "https://auditservice.dev.azure.com/org/audit/auditlog"
        assert kwargs["params"]["continuationToken"] == "t1"
        assert kwargs["params"]["batchSize"] == 1
        assert kwargs["params"]["skipAggregation"] is True
        assert kwargs["params"]["startTime"].startswith("2024-01-01")

    @staticmethod
    def test_stops_without_token(api_call: ApiCall) -> None:
        with patch.object(
            requests.Session,
            "request",
            return_value=_page([_ENTRY], has_more=True, cont=None),
        ) as req:
            assert len(list_audit_log(api_call)) == 1
        assert req.call_count == 1


class TestAuditStreams:
    @staticmethod
    def test_list(api_call: ApiCall) -> None:
        payload = {
            "count": 1,
            "value": [{"id": 1, "consumerType": "Splunk", "status": 1}],
        }
        with patch.object(
            requests.Session, "request", return_value=_make_mock_response(payload)
        ) as req:
            streams = list_audit_streams(api_call)
        assert streams[0].consumer_type == "Splunk"
        assert req.call_args.kwargs["url"].endswith("/audit/streams")

    @staticmethod
    def test_create(api_call: ApiCall) -> None:
        request = AuditStreamCreateRequest(
            consumer_type="Splunk", consumer_inputs={"SplunkUrl": "u"}
        )
        with patch.object(
            requests.Session,
            "request",
            return_value=_make_mock_response({"id": 2, "consumerType": "Splunk"}),
        ) as req:
            stream = post_audit_stream(api_call, request, days_to_backfill=3)
        assert stream.id == 2
        assert req.call_args.args[0] == "POST"
        assert req.call_args.kwargs["params"]["daysToBackfill"] == 3
        assert req.call_args.kwargs["json"] == {
            "consumerType": "Splunk",
            "consumerInputs": {"SplunkUrl": "u"},
        }
