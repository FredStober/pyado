"""Azure DevOps audit log and audit stream API wrappers (organisation level).

The audit service lives on ``auditservice.dev.azure.com`` and needs an
organisation with Microsoft Entra ID backing plus the *View audit log* /
*Manage audit streams* permissions (or Project Collection Administrator).
Every function accepts the org-level :class:`~pyado.raw.ApiCall`
(``https://dev.azure.com/{org}/_apis``) and switches the host itself.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Iterator
from datetime import datetime
from typing import Any

from pydantic import Field

from pyado.raw._core import AdoBaseModel, ApiCall

__all__ = [
    "AuditLogEntry",
    "AuditStreamCreateRequest",
    "AuditStreamInfo",
    "iter_audit_log",
    "iter_audit_streams",
    "list_audit_log",
    "list_audit_streams",
    "post_audit_stream",
]

_VERSION = "7.1-preview.1"
_AUDIT_HOST = "auditservice.dev.azure.com"


class AuditLogEntry(AdoBaseModel, extra="ignore"):
    """A decorated audit log entry."""

    id: str
    action_id: str
    timestamp: datetime
    correlation_id: str | None = None
    activity_id: str | None = None
    actor_display_name: str | None = None
    actor_upn: str | None = Field(default=None, alias="actorUPN")
    actor_user_id: str | None = None
    authentication_mechanism: str | None = None
    scope_type: str | None = None
    scope_display_name: str | None = None
    scope_id: str | None = None
    project_id: str | None = None
    project_name: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    details: str | None = None
    area: str | None = None
    category: str | None = None
    category_display_name: str | None = None


class _AuditLogPage(AdoBaseModel):
    """Internal: one page of the audit log query."""

    decorated_audit_log_entries: list[AuditLogEntry] = Field(default_factory=list)
    continuation_token: str | None = None
    has_more: bool = False


class AuditStreamInfo(AdoBaseModel, extra="ignore"):
    """An audit stream (export of audit events to an external consumer)."""

    id: int
    consumer_type: str
    display_name: str | None = None
    consumer_inputs: dict[str, Any] = Field(default_factory=dict)
    status: int | str | None = None
    status_reason: str | None = None
    created_time: str | None = None
    updated_time: str | None = None


class AuditStreamCreateRequest(AdoBaseModel):
    """Request body to create an audit stream.

    ``consumer_inputs`` carry the consumer specific settings, e.g.
    ``{"SplunkUrl": ..., "SplunkEventCollectorToken": ...}`` for Splunk.
    """

    consumer_type: str
    consumer_inputs: dict[str, str]
    display_name: str | None = None


class _AuditStreamPage(AdoBaseModel):
    value: list[AuditStreamInfo] = Field(default_factory=list)


def _audit(org_api_call: ApiCall) -> ApiCall:
    """Return the org call re-targeted at the audit host."""
    return org_api_call.with_host(_AUDIT_HOST)


def iter_audit_log(
    org_api_call: ApiCall,
    *,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    batch_size: int | None = None,
    skip_aggregation: bool = False,
) -> Iterator[AuditLogEntry]:
    """Iterate over audit log entries, following the continuation token.

    Args:
        org_api_call: Organisation-level ADO API call.
        start_time: Start of the download window.
        end_time: End of the download window.
        batch_size: Maximum entries per request.
        skip_aggregation: Keep access-log events as individual entries.

    Yields:
        AuditLogEntry for each entry in the window.
    """
    base: dict[str, int | str | bool] = {}
    if start_time is not None:
        base["startTime"] = start_time.isoformat()
    if end_time is not None:
        base["endTime"] = end_time.isoformat()
    if batch_size is not None:
        base["batchSize"] = batch_size
    if skip_aggregation:
        base["skipAggregation"] = True
    call = _audit(org_api_call)
    continuation: str | None = None
    while True:
        parameters = dict(base)
        if continuation:
            parameters["continuationToken"] = continuation
        response = call.get(
            "audit", "auditlog", parameters=parameters, version=_VERSION
        )
        page = _AuditLogPage.model_validate(response)
        yield from page.decorated_audit_log_entries
        continuation = page.continuation_token
        if not page.has_more or not continuation:
            return


def list_audit_log(
    org_api_call: ApiCall,
    *,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    batch_size: int | None = None,
    skip_aggregation: bool = False,
) -> list[AuditLogEntry]:
    """Return all audit log entries of the window as a list."""
    return list(
        iter_audit_log(
            org_api_call,
            start_time=start_time,
            end_time=end_time,
            batch_size=batch_size,
            skip_aggregation=skip_aggregation,
        )
    )


def iter_audit_streams(org_api_call: ApiCall) -> Iterator[AuditStreamInfo]:
    """Iterate over the audit streams of an organisation.

    Args:
        org_api_call: Organisation-level ADO API call.

    Yields:
        AuditStreamInfo for each stream.
    """
    response = _audit(org_api_call).get("audit", "streams", version=_VERSION)
    yield from _AuditStreamPage.model_validate(response).value


def list_audit_streams(org_api_call: ApiCall) -> list[AuditStreamInfo]:
    """Return all audit streams of an organisation as a list."""
    return list(iter_audit_streams(org_api_call))


def post_audit_stream(
    org_api_call: ApiCall,
    request: AuditStreamCreateRequest,
    *,
    days_to_backfill: int = 0,
) -> AuditStreamInfo:
    """Create an audit stream.

    Args:
        org_api_call: Organisation-level ADO API call.
        request: Consumer type and inputs.
        days_to_backfill: Days of earlier audit data replayed into the stream
            (0 streams only new events).

    Returns:
        AuditStreamInfo for the new stream.
    """
    response = _audit(org_api_call).post(
        "audit",
        "streams",
        parameters={"daysToBackfill": days_to_backfill},
        json=request.model_dump(mode="json", by_alias=True, exclude_none=True),
        version=_VERSION,
    )
    return AuditStreamInfo.model_validate(response)
