"""Tests for pyado.raw.notification — notification subscription wrappers."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import ClassVar
from unittest.mock import patch

import requests

from pyado.raw import (
    ApiCall,
    NotificationChannel,
    NotificationFilter,
    NotificationScope,
    NotificationSubscription,
    NotificationSubscriptionCreate,
    NotificationSubscriptionUpdate,
    iter_notification_subscriptions,
    list_notification_subscriptions,
)
from pyado.raw.settings.notification import (
    delete_notification_subscription,
    get_notification_subscription,
    patch_notification_subscription,
    post_notification_subscription,
)
from tests.conftest import _make_mock_response


class TestListNotificationSubscriptions:
    @staticmethod
    def test_returns_list_of_subscriptions(api_call: ApiCall) -> None:
        payload = {
            "count": 1,
            "value": [
                {
                    "id": "sub-1",
                    "description": "Build completed",
                    "filter": {
                        "type": "Expression",
                        "eventType": "ms.vss-build.build-completed-event",
                    },
                    "subscriber": {"id": "user-1", "displayName": "Alice"},
                    "channel": {"type": "EmailHtml"},
                    "scope": {"type": "project", "id": "proj-1"},
                    "status": "enabled",
                }
            ],
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            results = list_notification_subscriptions(api_call)
        assert isinstance(results, list)
        assert len(results) == 1
        assert isinstance(results[0], NotificationSubscription)
        assert results[0].id == "sub-1"
        assert results[0].description == "Build completed"
        assert results[0].status == "enabled"

    @staticmethod
    def test_returns_empty_list_when_no_subscriptions(api_call: ApiCall) -> None:
        payload: dict[str, object] = {"count": 0, "value": []}
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            results = list_notification_subscriptions(api_call)
        assert results == []

    @staticmethod
    def test_optional_fields_default_correctly(api_call: ApiCall) -> None:
        payload = {"value": [{"id": "sub-2"}]}
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            results = list_notification_subscriptions(api_call)
        assert not results[0].description
        assert results[0].status is None
        assert results[0].url is None
        assert results[0].flags is None
        assert results[0].permissions is None
        assert results[0].admin_settings is None
        assert results[0].diagnostics is None
        assert results[0].extended_properties is None
        assert results[0].user_settings is None
        assert results[0].filter is None
        assert results[0].channel is None
        assert results[0].scope is None
        assert results[0].subscriber is None

    @staticmethod
    def test_extra_fields_parsed(api_call: ApiCall) -> None:
        payload = {
            "value": [
                {
                    "id": "sub-5",
                    "url": "https://dev.azure.com/_apis/notification/subscriptions/sub-5",
                    "flags": "groupSubscription, canOptOut",
                    "permissions": "view",
                    "adminSettings": {"blockUserOptOut": False},
                    "diagnostics": {"deliveryResults": {}},
                    "extendedProperties": {},
                    "userSettings": {"optedOut": False},
                }
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            results = list_notification_subscriptions(api_call)
        assert results[0].flags == "groupSubscription, canOptOut"
        assert results[0].permissions == "view"
        assert results[0].admin_settings is not None
        assert results[0].admin_settings.block_user_opt_out is False
        assert results[0].user_settings is not None
        assert results[0].user_settings.opted_out is False


class TestIterNotificationSubscriptions:
    @staticmethod
    def test_yields_subscriptions(api_call: ApiCall) -> None:
        payload = {
            "value": [
                {"id": "sub-3", "description": "PR created"},
                {"id": "sub-4", "description": "PR updated"},
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            results = list(iter_notification_subscriptions(api_call))
        assert len(results) == 2
        assert results[0].id == "sub-3"
        assert results[1].id == "sub-4"


class TestGetNotificationSubscription:
    @staticmethod
    def test_returns_subscription(api_call: ApiCall) -> None:
        payload = {"id": "sub-get-1", "description": "Get test"}
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_notification_subscription(api_call, "sub-get-1")
        assert isinstance(result, NotificationSubscription)
        assert result.id == "sub-get-1"
        assert result.description == "Get test"


class TestPostNotificationSubscription:
    @staticmethod
    def test_creates_subscription(api_call: ApiCall) -> None:
        payload = {"id": "sub-post-1", "description": "Post test", "status": "enabled"}
        mock_resp = _make_mock_response(payload)
        body = NotificationSubscriptionCreate(
            description="Post test",
            filter=NotificationFilter(
                type="Expression", event_type="ms.vss-build.build-completed-event"
            ),
            channel=NotificationChannel(type="EmailHtml"),
            scope=NotificationScope(type="project", id="proj-1"),
        )
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            result = post_notification_subscription(api_call, body)
        assert mock_req.call_args.kwargs["json"] == {
            "description": "Post test",
            "filter": {
                "type": "Expression",
                "eventType": "ms.vss-build.build-completed-event",
            },
            "channel": {"type": "EmailHtml"},
            "scope": {"type": "project", "id": "proj-1"},
        }
        assert isinstance(result, NotificationSubscription)
        assert result.id == "sub-post-1"
        assert result.status == "enabled"


class TestPatchNotificationSubscription:
    @staticmethod
    def test_updates_subscription(api_call: ApiCall) -> None:
        payload = {"id": "sub-patch-1", "description": "Updated", "status": "disabled"}
        mock_resp = _make_mock_response(payload)
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            result = patch_notification_subscription(
                api_call,
                "sub-patch-1",
                NotificationSubscriptionUpdate(status="disabled"),
            )
        assert mock_req.call_args.kwargs["json"] == {"status": "disabled"}
        assert isinstance(result, NotificationSubscription)
        assert result.id == "sub-patch-1"
        assert result.status == "disabled"


class TestDeleteNotificationSubscription:
    @staticmethod
    def test_deletes_subscription(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response(None)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            delete_notification_subscription(api_call, "sub-del-1")


class TestLiveShapes:
    """Shapes captured from a live organisation (anonymised)."""

    _ACTOR: ClassVar[dict[str, object]] = {
        "id": "1",
        "description": "PR comment",
        "filter": {
            "type": "Actor",
            "inclusions": ["author", "commenters"],
            "exclusions": ["initiator"],
            "criteria": {
                "clauses": [
                    {
                        "logicalOperator": "",
                        "fieldName": "Deleted comment",
                        "operator": "=",
                        "value": "Not Deleted",
                        "index": 1,
                    }
                ],
                "groups": [{"start": 2, "end": 3}],
                "maxGroupLevel": 0,
            },
            "eventType": "ms.vss-code.git-pullrequest-comment-event",
        },
        "subscriber": {
            "displayName": "Team",
            "id": "u1",
            "uniqueName": "t",
            "isContainer": True,
        },
        "channel": {"type": "User", "useCustomAddress": False},
        "scope": {"type": "none", "id": "0" * 8, "name": None},
        "lastModifiedBy": {"displayName": "A", "id": "u2"},
        "modifiedDate": "2023-01-13T22:42:37.66Z",
        "userSettings": {"optedOut": False},
    }

    def test_actor_filter_with_criteria_parses(self, api_call: ApiCall) -> None:
        mock_resp = _make_mock_response(self._ACTOR)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_notification_subscription(api_call, "1")
        assert result.filter is not None
        assert result.filter.inclusions == ["author", "commenters"]
        assert result.filter.criteria is not None
        assert result.filter.criteria.clauses[0].field_name == "Deleted comment"
        assert result.filter.criteria.groups[0].level is None
        assert result.subscriber is not None
        assert result.subscriber.is_container is True
        assert result.channel is not None
        assert result.channel.use_custom_address is False
        assert result.modified_date is not None

    def test_artifact_filter_parses(self, api_call: ApiCall) -> None:
        payload = {
            "id": "2",
            "filter": {
                "type": "Artifact",
                "artifactUri": "vstfs:///Wiki/WikiPageId/p%2fw%2f1",
                "artifactId": "p/w/1",
                "artifactType": "WikiPageId",
                "eventType": "",
            },
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_notification_subscription(api_call, "2")
        assert result.filter is not None
        assert result.filter.artifact_type == "WikiPageId"


class TestPartialUpdate:
    @staticmethod
    def test_explicit_none_clears_and_unassigned_is_omitted(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response({"id": "1"})
        update = NotificationSubscriptionUpdate(description=None, status="enabled")
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            patch_notification_subscription(api_call, "1", update)
        assert mock_req.call_args.kwargs["json"] == {
            "description": None,
            "status": "enabled",
        }
