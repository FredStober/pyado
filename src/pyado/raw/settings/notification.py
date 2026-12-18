"""Azure DevOps notification subscription API wrappers."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from collections.abc import Iterator
from datetime import datetime
from typing import Any

from pydantic import Field

from pyado.raw._core import AdoBaseModel, ApiCall

__all__ = [
    "NotificationAdminSettings",
    "NotificationChannel",
    "NotificationCriteria",
    "NotificationExpressionClause",
    "NotificationExpressionGroup",
    "NotificationFilter",
    "NotificationIdentity",
    "NotificationScope",
    "NotificationSubscription",
    "NotificationSubscriptionCreate",
    "NotificationSubscriptionUpdate",
    "NotificationUserSettings",
    "delete_notification_subscription",
    "get_notification_subscription",
    "iter_notification_subscriptions",
    "list_notification_subscriptions",
    "patch_notification_subscription",
    "post_notification_subscription",
]

_NOTIFICATION_API_VERSION = "7.1"


class NotificationIdentity(AdoBaseModel):
    """Identity reference (subscriber, last modifier) of a subscription."""

    id: str | None = None
    display_name: str | None = None
    unique_name: str | None = None
    is_container: bool | None = None


class NotificationScope(AdoBaseModel):
    """Scope a subscription is tied to.

    ``type="project"`` with the project GUID in ``id`` ties a subscription to
    one project; the live default for personal subscriptions is
    ``type="none"`` with an all-zero ``id``.
    """

    type: str | None = None
    id: str | None = None
    name: str | None = None


class NotificationChannel(AdoBaseModel):
    """Delivery channel (``EmailHtml``, ``EmailPlaintext``, ``User``, ...)."""

    type: str
    address: str | None = None
    use_custom_address: bool | None = None


class NotificationExpressionClause(AdoBaseModel):
    """One clause of an expression filter (``field operator value``)."""

    field_name: str
    operator: str
    value: str
    logical_operator: str | None = None
    index: int | None = None


class NotificationExpressionGroup(AdoBaseModel):
    """A parenthesised group of clauses (indexes into ``clauses``)."""

    start: int
    end: int
    level: int | None = None


class NotificationCriteria(AdoBaseModel):
    """Expression filter criteria."""

    clauses: list[NotificationExpressionClause] = Field(default_factory=list)
    groups: list[NotificationExpressionGroup] = Field(default_factory=list)
    max_group_level: int = 0


class NotificationFilter(AdoBaseModel):
    """Which events a subscription reacts to.

    ``type`` is ``Expression`` (``event_type`` plus ``criteria``), ``Actor``
    (``inclusions`` / ``exclusions`` such as ``requestedFor``) or ``Artifact``
    (a followed artifact: ``artifact_id`` / ``artifact_type`` /
    ``artifact_uri``).
    """

    type: str
    event_type: str | None = None
    criteria: NotificationCriteria | None = None
    inclusions: list[str] | None = None
    exclusions: list[str] | None = None
    artifact_id: str | None = None
    artifact_type: str | None = None
    artifact_uri: str | None = None


class NotificationUserSettings(AdoBaseModel):
    """Per-user settings of a subscription."""

    opted_out: bool | None = None


class NotificationAdminSettings(AdoBaseModel):
    """Administrator settings of a subscription."""

    block_user_opt_out: bool | None = None


class NotificationSubscription(AdoBaseModel):
    """A single ADO notification subscription."""

    id: str
    description: str = ""
    filter: NotificationFilter | None = None
    subscriber: NotificationIdentity | None = None
    channel: NotificationChannel | None = None
    scope: NotificationScope | None = None
    status: str | None = None
    url: str | None = None
    flags: str | None = None
    permissions: str | None = None
    last_modified_by: NotificationIdentity | None = None
    modified_date: datetime | None = None
    admin_settings: NotificationAdminSettings | None = None
    user_settings: NotificationUserSettings | None = None
    diagnostics: dict[str, Any] | None = None
    extended_properties: dict[str, str] | None = None


class NotificationSubscriptionCreate(AdoBaseModel):
    """Body of :func:`post_notification_subscription`.

    Set ``scope=NotificationScope(type="project", id=<project id>)`` to tie
    the subscription to a project; without it ADO creates an organisation
    wide one.

    Attributes:
        description: Free-text description.
        filter: Events to react to.
        channel: Delivery channel.
        subscriber: Who receives it (omit for the calling user).
        scope: Project the subscription belongs to.
    """

    description: str | None = None
    filter: NotificationFilter
    channel: NotificationChannel
    subscriber: NotificationIdentity | None = None
    scope: NotificationScope | None = None


class NotificationSubscriptionUpdate(AdoBaseModel):
    """Body of :func:`patch_notification_subscription`; unassigned fields are not sent.

    A field assigned ``None`` explicitly is sent as ``null``.

    Attributes:
        description: New description.
        filter: New event filter.
        channel: New delivery channel.
        scope: New scope.
        status: New status (``enabled`` / ``disabledByUser`` ...).
        admin_settings: Administrator settings.
        user_settings: Per-user settings.
    """

    description: str | None = None
    filter: NotificationFilter | None = None
    channel: NotificationChannel | None = None
    scope: NotificationScope | None = None
    status: str | None = None
    admin_settings: NotificationAdminSettings | None = None
    user_settings: NotificationUserSettings | None = None


def _dump(model: AdoBaseModel, *, partial: bool = False) -> dict[str, Any]:
    """Serialise a request model (camelCase).

    Args:
        model: The request model.
        partial: For PATCH bodies: send only assigned fields (an explicit
            ``None`` becomes ``null``) instead of dropping every ``None``.

    Returns:
        JSON-compatible request body.
    """
    if partial:
        return model.model_dump(mode="json", by_alias=True, exclude_unset=True)
    return model.model_dump(mode="json", by_alias=True, exclude_none=True)


def iter_notification_subscriptions(
    org_api_call: ApiCall,
) -> Iterator[NotificationSubscription]:
    """Iterate over all notification subscriptions in the organisation.

    The endpoint is org-scoped; filter to a specific project client-side
    by inspecting ``subscription.scope``.

    Args:
        org_api_call: Organisation-level ADO API call.

    Yields:
        NotificationSubscription for each subscription.
    """
    result = org_api_call.get(
        "notification",
        "subscriptions",
        version=_NOTIFICATION_API_VERSION,
    )
    for item in result.get("value", []):
        yield NotificationSubscription.model_validate(item)


def list_notification_subscriptions(
    org_api_call: ApiCall,
) -> list[NotificationSubscription]:
    """Return all notification subscriptions in the organisation as a list."""
    return list(iter_notification_subscriptions(org_api_call))


def get_notification_subscription(
    org_api_call: ApiCall,
    subscription_id: str,
) -> NotificationSubscription:
    """Fetch a single notification subscription by ID.

    Args:
        org_api_call: Organisation-level ADO API call.
        subscription_id: Subscription identifier (GUID or numeric string).

    Returns:
        NotificationSubscription parsed from the API response.
    """
    result = org_api_call.get(
        "notification",
        "subscriptions",
        subscription_id,
        version=_NOTIFICATION_API_VERSION,
    )
    return NotificationSubscription.model_validate(result)


def post_notification_subscription(
    org_api_call: ApiCall,
    body: NotificationSubscriptionCreate,
) -> NotificationSubscription:
    """Create a new notification subscription.

    Args:
        org_api_call: Organisation-level ADO API call.
        body: Subscription to create (description, filter, channel,
            subscriber, scope).

    Returns:
        NotificationSubscription for the newly created subscription.
    """
    result = org_api_call.post(
        "notification",
        "subscriptions",
        json=_dump(body),
        version=_NOTIFICATION_API_VERSION,
    )
    return NotificationSubscription.model_validate(result)


def patch_notification_subscription(
    org_api_call: ApiCall,
    subscription_id: str,
    body: NotificationSubscriptionUpdate,
) -> NotificationSubscription:
    """Update an existing notification subscription via PATCH.

    Args:
        org_api_call: Organisation-level ADO API call.
        subscription_id: Subscription identifier (GUID or numeric string).
        body: Fields to change; ``None`` fields are not sent.

    Returns:
        Updated NotificationSubscription parsed from the API response.
    """
    result = org_api_call.patch(
        "notification",
        "subscriptions",
        subscription_id,
        json=_dump(body, partial=True),
        version=_NOTIFICATION_API_VERSION,
    )
    return NotificationSubscription.model_validate(result)


def delete_notification_subscription(
    org_api_call: ApiCall,
    subscription_id: str,
) -> None:
    """Delete a notification subscription.

    Args:
        org_api_call: Organisation-level ADO API call.
        subscription_id: Subscription identifier (GUID or numeric string).
    """
    org_api_call.delete(
        "notification",
        "subscriptions",
        subscription_id,
        version=_NOTIFICATION_API_VERSION,
    )
