"""Tests for the OOP wrappers of the audit log and audit streams."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from pyado.oop import Organization
from pyado.raw import AuditStreamCreateRequest
from tests.oop.conftest import _make_service

WINDOW = datetime(2026, 1, 1, tzinfo=UTC)
SENTINEL: Any = object()  # shared sentinel


def _iter(*items: Any) -> MagicMock:
    return MagicMock(side_effect=lambda *_a, **_k: iter(items))


class TestAuditLog:
    @staticmethod
    @pytest.fixture
    def org() -> Organization:
        return _make_service().org

    @staticmethod
    def test_audit_log_passes_window(org: Organization) -> None:
        with patch(
            "pyado.oop.organization.raw.iter_audit_log", _iter(SENTINEL)
        ) as mock_iter:
            result = org.list_audit_log(
                start_time=WINDOW, end_time=WINDOW, batch_size=10, skip_aggregation=True
            )
        assert result == [SENTINEL]
        assert mock_iter.call_args.kwargs == {
            "start_time": WINDOW,
            "end_time": WINDOW,
            "batch_size": 10,
            "skip_aggregation": True,
        }

    @staticmethod
    def test_streams(org: Organization) -> None:
        request = AuditStreamCreateRequest(consumer_type="Splunk", consumer_inputs={})
        with (
            patch("pyado.oop.organization.raw.iter_audit_streams", _iter(SENTINEL)),
            patch(
                "pyado.oop.organization.raw.post_audit_stream", return_value=SENTINEL
            ) as mock_post,
        ):
            assert org.list_audit_streams() == [SENTINEL]
            assert org.create_audit_stream(request, days_to_backfill=7) == SENTINEL
        assert mock_post.call_args.kwargs == {"days_to_backfill": 7}
