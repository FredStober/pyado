"""Tests for pyado.raw.identity module."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import Any
from unittest.mock import patch
from uuid import UUID

import pytest
import requests

from pyado.exceptions import AzureDevOpsBadRequestError, AzureDevOpsNotFoundError
from pyado.raw import (
    AccessLevel,
    GraphGroup,
    GraphMembership,
    GraphUser,
    IdentityMembership,
    UserEntitlement,
    UserEntitlementCreateRequest,
    delete_graph_membership,
    get_graph_user,
    get_identities,
    get_identities_by_ids,
    get_session,
    get_vssps_api_call,
    iter_graph_groups,
    iter_graph_memberships,
    iter_graph_users,
    iter_personal_access_tokens,
    iter_user_entitlements,
    list_graph_groups,
    list_graph_users,
    list_user_entitlements,
    patch_user_entitlement,
    post_user_entitlement,
    put_graph_membership,
    query_graph_groups,
    query_graph_users,
)
from pyado.raw._core import ApiCall
from pyado.raw.core.identity import (
    list_graph_memberships,
    list_personal_access_tokens,
)
from tests.conftest import ACCESS_TOKEN, _make_mock_response

_USER_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
_DESCRIPTOR = "aad.dXNlcjEyMw"
_CONTAINER_DESCRIPTOR = "vssgp.Z3JvdXA"


def _make_identity_dict(identity_id: str = "id-001") -> dict[str, Any]:
    """Create a minimal valid IdentityInfo dict."""
    return {
        "id": identity_id,
        "providerDisplayName": "Test User",
        "subjectDescriptor": "aad.desc",
        "isActive": True,
        "isContainer": False,
    }


def _make_graph_group_dict(descriptor: str = "group-desc-001") -> dict[str, Any]:
    """Create a minimal valid GraphGroup dict."""
    return {
        "displayName": "My Group",
        "descriptor": descriptor,
        "principalName": "[Project]\\My Group",
        "subjectKind": "group",
    }


def _make_graph_user_dict(descriptor: str = _DESCRIPTOR) -> dict[str, Any]:
    """Create a minimal valid GraphUser dict."""
    return {
        "descriptor": descriptor,
        "displayName": "Alice Smith",
        "subjectKind": "user",
        "principalName": "alice@example.com",
        "mailAddress": "alice@example.com",
        "origin": "aad",
        "originId": "orig-001",
        "isDeletedInOrigin": False,
    }


def _make_user_entitlement_dict(user_id: str = _USER_ID) -> dict[str, Any]:
    """Create a minimal valid UserEntitlement dict."""
    return {
        "id": user_id,
        "user": _make_graph_user_dict(),
        "accessLevel": {
            "accountLicenseType": "express",
            "licensingSource": "account",
        },
    }


class TestGetVsspsApiCall:
    """Tests for get_vssps_api_call."""

    @staticmethod
    def test_url_contains_vssps_host() -> None:
        """Returned ApiCall URL uses the vssps.dev.azure.com host."""
        api_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        assert "vssps.dev.azure.com" in api_call.url.unicode_string()

    @staticmethod
    def test_url_contains_org_name() -> None:
        """Returned ApiCall URL contains the organisation name."""
        api_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "acme-corp")
        assert "acme-corp" in api_call.url.unicode_string()


class TestGetIdentities:
    """Tests for get_identities (answers are positional, ``null`` = unresolved)."""

    @staticmethod
    def _call() -> ApiCall:
        return get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")

    def test_keys_result_by_requested_descriptor(self) -> None:
        """Entries are paired with the request by position, not by order of keys."""
        response_data = {
            "count": 2,
            "value": [
                _make_identity_dict("id-001"),
                _make_identity_dict("id-002"),
            ],
        }
        mock_response = _make_mock_response(response_data)
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = get_identities(self._call(), ["aadgp.a", "vssgp.b"])
        assert list(result) == ["aadgp.a", "vssgp.b"]
        assert result["aadgp.a"].id == "id-001"
        assert result["vssgp.b"].id == "id-002"

    def test_unresolved_descriptor_is_omitted_not_shifted(self) -> None:
        """A null in the middle must not shift later identities."""
        response_data = {
            "count": 3,
            "value": [_make_identity_dict("id-001"), None, _make_identity_dict("id-3")],
        }
        mock_response = _make_mock_response(response_data)
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = get_identities(self._call(), ["d1", "bogus", "d3"])
        assert set(result) == {"d1", "d3"}
        assert result["d3"].id == "id-3"

    def test_strict_raises_for_unresolved(self) -> None:
        mock_response = _make_mock_response({"value": [None]})
        with (
            patch.object(requests.Session, "request", return_value=mock_response),
            pytest.raises(AzureDevOpsNotFoundError, match="bogus"),
        ):
            get_identities(self._call(), ["bogus"], strict=True)

    def test_strict_passes_when_all_resolved(self) -> None:
        mock_response = _make_mock_response({"value": [_make_identity_dict()]})
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = get_identities(self._call(), ["d1"], strict=True)
        assert list(result) == ["d1"]

    def test_uses_subject_descriptors_query_parameter(self) -> None:
        """``descriptors=`` with subject descriptors yields only nulls on ADO."""
        mock_response = _make_mock_response({"value": [_make_identity_dict()]})
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            get_identities(self._call(), ["desc-a", "desc-b"])
        params = mock_req.call_args[1]["params"]
        assert params["subjectDescriptors"] == "desc-a,desc-b"
        assert "descriptors" not in params

    def test_long_lists_are_split_into_several_requests(self) -> None:
        descriptors = [f"aad.{i:04d}" + "x" * 90 for i in range(200)]
        mock_response = _make_mock_response({"value": [_make_identity_dict()]})
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            get_identities(self._call(), descriptors)
        assert mock_req.call_count > 1
        sent = [
            d
            for call in mock_req.call_args_list
            for d in call[1]["params"]["subjectDescriptors"].split(",")
        ]
        assert sent == descriptors

    def test_membership_fields_are_parsed(self) -> None:
        data = {
            **_make_identity_dict(),
            "descriptor": "Microsoft.TeamFoundation.Identity;S-1-9-1",
            "members": ["m1"],
            "memberOf": ["g1"],
        }
        mock_response = _make_mock_response({"value": [data]})
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = get_identities(self._call(), ["d1"])
        assert result["d1"].members == ["m1"]
        assert result["d1"].member_of == ["g1"]
        assert result["d1"].descriptor == "Microsoft.TeamFoundation.Identity;S-1-9-1"


class TestIterGraphGroups:
    """Tests for iter_graph_groups."""

    @staticmethod
    def test_yields_graph_groups() -> None:
        """Yields GraphGroup objects for each group in the response."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        response_data = {
            "value": [_make_graph_group_dict(), _make_graph_group_dict("g-002")]
        }
        mock_response = _make_mock_response(response_data)
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = list(iter_graph_groups(vssps_call))
        assert len(result) == 2
        assert all(isinstance(item, GraphGroup) for item in result)
        assert result[0].display_name == "My Group"


class TestListGraphGroups:
    """Tests for list_graph_groups."""

    @staticmethod
    def test_returns_list(api_call: ApiCall) -> None:
        """Returns a list wrapping iter_graph_groups results."""
        with patch("pyado.raw.core.identity.iter_graph_groups", return_value=iter([])):
            result = list_graph_groups(api_call)
        assert result == []


class TestGetGraphUser:
    """Tests for get_graph_user."""

    @staticmethod
    def test_returns_graph_user() -> None:
        """Returns a GraphUser object for the requested descriptor."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        mock_response = _make_mock_response(_make_graph_user_dict())
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = get_graph_user(vssps_call, _DESCRIPTOR)
        assert isinstance(result, GraphUser)
        assert result.descriptor == _DESCRIPTOR
        assert result.display_name == "Alice Smith"

    @staticmethod
    def test_descriptor_in_url() -> None:
        """The subject descriptor appears in the request URL."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        mock_response = _make_mock_response(_make_graph_user_dict())
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            get_graph_user(vssps_call, _DESCRIPTOR)
        called_url: str = mock_req.call_args.kwargs["url"]
        assert _DESCRIPTOR in called_url


class TestIterGraphUsers:
    """Tests for iter_graph_users."""

    @staticmethod
    def test_yields_graph_users() -> None:
        """Yields GraphUser objects for each user in the response."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        response_data = {
            "value": [
                _make_graph_user_dict(),
                _make_graph_user_dict("aad.second"),
            ]
        }
        mock_response = _make_mock_response(response_data)
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = list(iter_graph_users(vssps_call))
        assert len(result) == 2
        assert all(isinstance(item, GraphUser) for item in result)

    @staticmethod
    def test_yields_empty_when_no_users() -> None:
        """Yields nothing when the value list is empty."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        mock_response = _make_mock_response({"value": []})
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = list(iter_graph_users(vssps_call))
        assert result == []


class TestListGraphUsers:
    """Tests for list_graph_users."""

    @staticmethod
    def test_returns_list(api_call: ApiCall) -> None:
        """Returns a list wrapping iter_graph_users results."""
        with patch("pyado.raw.core.identity.iter_graph_users", return_value=iter([])):
            result = list_graph_users(api_call)
        assert result == []


class TestAddGraphMembership:
    """Tests for put_graph_membership."""

    @staticmethod
    def test_returns_membership() -> None:
        """Returns a GraphMembership linking member to container."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        payload = {
            "containerDescriptor": _CONTAINER_DESCRIPTOR,
            "memberDescriptor": _DESCRIPTOR,
        }
        mock_response = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = put_graph_membership(
                vssps_call, _DESCRIPTOR, _CONTAINER_DESCRIPTOR
            )
        assert isinstance(result, GraphMembership)
        assert result.container_descriptor == _CONTAINER_DESCRIPTOR
        assert result.member_descriptor == _DESCRIPTOR

    @staticmethod
    def test_sends_put_request() -> None:
        """Sends a PUT request to the memberships endpoint."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        payload = {
            "containerDescriptor": _CONTAINER_DESCRIPTOR,
            "memberDescriptor": _DESCRIPTOR,
        }
        mock_response = _make_mock_response(payload)
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            put_graph_membership(vssps_call, _DESCRIPTOR, _CONTAINER_DESCRIPTOR)
        assert mock_req.call_args.args[0] == "PUT"

    @staticmethod
    def test_descriptors_in_url() -> None:
        """Both subject and container descriptors appear in the request URL."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        payload = {
            "containerDescriptor": _CONTAINER_DESCRIPTOR,
            "memberDescriptor": _DESCRIPTOR,
        }
        mock_response = _make_mock_response(payload)
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            put_graph_membership(vssps_call, _DESCRIPTOR, _CONTAINER_DESCRIPTOR)
        called_url: str = mock_req.call_args.kwargs["url"]
        assert _DESCRIPTOR in called_url
        assert _CONTAINER_DESCRIPTOR in called_url


class TestRemoveGraphMembership:
    """Tests for delete_graph_membership."""

    @staticmethod
    def test_sends_delete_request() -> None:
        """Sends a DELETE request to the memberships endpoint."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        mock_response = _make_mock_response(None)
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            delete_graph_membership(vssps_call, _DESCRIPTOR, _CONTAINER_DESCRIPTOR)
        assert mock_req.call_args.args[0] == "DELETE"

    @staticmethod
    def test_descriptors_in_url() -> None:
        """Both subject and container descriptors appear in the DELETE URL."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        mock_response = _make_mock_response(None)
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            delete_graph_membership(vssps_call, _DESCRIPTOR, _CONTAINER_DESCRIPTOR)
        called_url: str = mock_req.call_args.kwargs["url"]
        assert _DESCRIPTOR in called_url
        assert _CONTAINER_DESCRIPTOR in called_url


class TestIterUserEntitlements:
    """Tests for iter_user_entitlements."""

    @staticmethod
    def test_yields_user_entitlements() -> None:
        """Yields UserEntitlement objects from the members field."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        response_data = {
            "members": [
                _make_user_entitlement_dict(),
                _make_user_entitlement_dict("bbbbbbbb-cccc-dddd-eeee-ffffffffffff"),
            ],
            "totalCount": 2,
        }
        mock_response = _make_mock_response(response_data)
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = list(iter_user_entitlements(vssps_call))
        assert len(result) == 2
        assert all(isinstance(item, UserEntitlement) for item in result)

    @staticmethod
    def test_yields_empty_when_no_members() -> None:
        """Yields nothing when the members list is empty."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        mock_response = _make_mock_response({"members": [], "totalCount": 0})
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = list(iter_user_entitlements(vssps_call))
        assert result == []


class TestListUserEntitlements:
    """Tests for list_user_entitlements."""

    @staticmethod
    def test_returns_list(api_call: ApiCall) -> None:
        """Returns a list wrapping iter_user_entitlements results."""
        with patch(
            "pyado.raw.core.identity.iter_user_entitlements", return_value=iter([])
        ):
            result = list_user_entitlements(api_call)
        assert result == []


class TestAddUserEntitlement:
    """Tests for post_user_entitlement."""

    @staticmethod
    def test_failure_raises() -> None:
        """An isSuccess=false result raises instead of returning None."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        mock_response = _make_mock_response(
            {"isSuccess": False, "errors": [{"key": 1, "value": "bad"}]}
        )
        request = TestAddUserEntitlement._make_request()
        with (
            patch.object(requests.Session, "request", return_value=mock_response),
            pytest.raises(AzureDevOpsBadRequestError),
        ):
            post_user_entitlement(vssps_call, request)

    @staticmethod
    def _make_request() -> UserEntitlementCreateRequest:
        user = GraphUser(
            descriptor=_DESCRIPTOR,
            display_name="Alice Smith",
            subject_kind="user",
            principal_name="alice@example.com",
        )
        access_level = AccessLevel(account_license_type="express")
        return UserEntitlementCreateRequest(user=user, access_level=access_level)

    @staticmethod
    def test_returns_user_entitlement() -> None:
        """Returns the UserEntitlement from the operation result."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        op_result = {
            "isSuccess": True,
            "result": _make_user_entitlement_dict(),
        }
        mock_response = _make_mock_response(op_result)
        request = TestAddUserEntitlement._make_request()
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = post_user_entitlement(vssps_call, request)
        assert isinstance(result, UserEntitlement)
        assert result.id == UUID(_USER_ID)

    @staticmethod
    def test_sends_post_request() -> None:
        """Sends a POST request to the userentitlements endpoint."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        op_result = {"isSuccess": True, "result": _make_user_entitlement_dict()}
        mock_response = _make_mock_response(op_result)
        request = TestAddUserEntitlement._make_request()
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            post_user_entitlement(vssps_call, request)
        assert mock_req.call_args.args[0] == "POST"

    @staticmethod
    def test_sends_json_body() -> None:
        """Sends the request body as JSON with camelCase keys."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        op_result = {"isSuccess": True, "result": _make_user_entitlement_dict()}
        mock_response = _make_mock_response(op_result)
        request = TestAddUserEntitlement._make_request()
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            post_user_entitlement(vssps_call, request)
        sent_json = mock_req.call_args.kwargs["json"]
        assert "user" in sent_json
        assert "accessLevel" in sent_json


class TestUpdateUserAccessLevel:
    """Tests for patch_user_entitlement."""

    @staticmethod
    def test_returns_updated_entitlement() -> None:
        """Returns the updated UserEntitlement from the operation result."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        op_result = {
            "isSuccess": True,
            "result": _make_user_entitlement_dict(),
        }
        mock_response = _make_mock_response(op_result)
        access_level = AccessLevel(account_license_type="express")
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = patch_user_entitlement(vssps_call, UUID(_USER_ID), access_level)
        assert isinstance(result, UserEntitlement)
        assert result.id == UUID(_USER_ID)

    @staticmethod
    def test_sends_patch_request() -> None:
        """Sends a PATCH request to the userentitlements endpoint."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        op_result = {"isSuccess": True, "result": _make_user_entitlement_dict()}
        mock_response = _make_mock_response(op_result)
        access_level = AccessLevel(account_license_type="express")
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            patch_user_entitlement(vssps_call, UUID(_USER_ID), access_level)
        assert mock_req.call_args.args[0] == "PATCH"

    @staticmethod
    def test_user_id_in_url() -> None:
        """The user UUID appears in the PATCH request URL."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        op_result = {"isSuccess": True, "result": _make_user_entitlement_dict()}
        mock_response = _make_mock_response(op_result)
        access_level = AccessLevel(account_license_type="express")
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            patch_user_entitlement(vssps_call, UUID(_USER_ID), access_level)
        called_url: str = mock_req.call_args.kwargs["url"]
        assert _USER_ID in called_url

    @staticmethod
    def test_sends_json_patch_body() -> None:
        """Sends a JSON Patch document replacing the /accessLevel path."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        op_result = {"isSuccess": True, "result": _make_user_entitlement_dict()}
        mock_response = _make_mock_response(op_result)
        access_level = AccessLevel(account_license_type="express")
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            patch_user_entitlement(vssps_call, UUID(_USER_ID), access_level)
        sent_json = mock_req.call_args.kwargs["json"]
        assert isinstance(sent_json, list)
        assert sent_json[0]["op"] == "replace"
        assert sent_json[0]["path"] == "/accessLevel"
        assert sent_json[0]["value"]["accountLicenseType"] == "express"


class TestListGraphMemberships:
    """Tests for list_graph_memberships."""

    @staticmethod
    def test_returns_sorted_member_descriptors() -> None:
        """Returns sorted member descriptor strings."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        payload = {
            "value": [
                {
                    "containerDescriptor": _CONTAINER_DESCRIPTOR,
                    "memberDescriptor": "aad.zzz",
                },
                {
                    "containerDescriptor": _CONTAINER_DESCRIPTOR,
                    "memberDescriptor": "aad.aaa",
                },
            ]
        }
        mock_response = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = list_graph_memberships(vssps_call, _CONTAINER_DESCRIPTOR)
        assert result == ["aad.aaa", "aad.zzz"]

    @staticmethod
    def test_returns_empty_list_when_no_response() -> None:
        """Returns empty list when API returns no body."""
        vssps_call = get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")
        mock_response = _make_mock_response(None)
        with patch.object(requests.Session, "request", return_value=mock_response):
            result = list_graph_memberships(vssps_call, _CONTAINER_DESCRIPTOR)
        assert result == []


def _pat_dict(valid_to: str = "2027-01-01T00:00:00Z") -> dict[str, Any]:
    return {"displayName": "ci", "scope": "app_token", "validTo": valid_to}


class TestIterPersonalAccessTokens:
    @staticmethod
    def test_reads_value_envelope() -> None:
        call = get_vssps_api_call(requests.Session(), "myorg")
        response = _make_mock_response({"value": [_pat_dict()]})
        with patch.object(requests.Session, "request", return_value=response) as m:
            result = list(iter_personal_access_tokens(call, "aad.xyz"))
        assert [t.display_name for t in result] == ["ci"]
        assert result[0].valid_to.year == 2027
        url = m.call_args.kwargs["url"]
        assert url == (
            "https://vssps.dev.azure.com/myorg/_apis/tokenadmin"
            "/personalaccesstokens/aad.xyz"
        )

    @staticmethod
    def test_reads_pat_tokens_envelope_and_follows_continuation() -> None:
        call = get_vssps_api_call(requests.Session(), "myorg")
        pages = [
            _make_mock_response(
                {"patTokens": [_pat_dict()], "continuationToken": "next"}
            ),
            _make_mock_response({"patTokens": [_pat_dict("2028-01-01T00:00:00Z")]}),
        ]
        with patch.object(requests.Session, "request", side_effect=pages) as m:
            result = list(iter_personal_access_tokens(call, "aad.xyz", page_size=1))
        assert [t.valid_to.year for t in result] == [2027, 2028]
        assert m.call_args_list[1].kwargs["params"]["continuationToken"] == "next"


class TestIterGraphMemberships:
    @staticmethod
    def test_yields_sorted_descriptors() -> None:
        call = get_vssps_api_call(requests.Session(), "myorg")
        payload = {
            "value": [
                {"containerDescriptor": "c", "memberDescriptor": "aad.b"},
                {"containerDescriptor": "c", "memberDescriptor": "aad.a"},
            ]
        }
        response = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=response):
            result = list(iter_graph_memberships(call, "c"))
        assert result == ["aad.a", "aad.b"]

    @staticmethod
    def test_yields_nothing_without_body() -> None:
        call = get_vssps_api_call(requests.Session(), "myorg")
        response = _make_mock_response(None)
        with patch.object(requests.Session, "request", return_value=response):
            assert list(iter_graph_memberships(call, "c")) == []


class TestListPersonalAccessTokens:
    @staticmethod
    def test_collects_all_tokens() -> None:
        call = get_vssps_api_call(requests.Session(), "myorg")
        response = _make_mock_response({"value": [_pat_dict()]})
        with patch.object(requests.Session, "request", return_value=response):
            result = list_personal_access_tokens(call, "aad.xyz")
        assert [t.display_name for t in result] == ["ci"]


class TestUserEntitlementHost:
    """Entitlements live on ``vsaex``; the vssps path answers 404 (measured)."""

    @staticmethod
    def _call() -> ApiCall:
        return get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")

    def test_list_uses_vsaex_host_and_userentitlements_path(self) -> None:
        mock_response = _make_mock_response({"members": [], "totalCount": 0})
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            list(iter_user_entitlements(self._call()))
        url = mock_req.call_args.kwargs["url"].split("?")[0]
        assert url == "https://vsaex.dev.azure.com/myorg/_apis/userentitlements"
        assert mock_req.call_args.kwargs["params"]["api-version"] == "7.1-preview.3"

    def test_list_follows_the_body_continuation_token(self) -> None:
        first = _make_mock_response(
            {"members": [_make_user_entitlement_dict()], "continuationToken": "c1"}
        )
        second = _make_mock_response(
            {
                "members": [
                    _make_user_entitlement_dict("bbbbbbbb-cccc-dddd-eeee-ffffffffffff")
                ],
                "continuationToken": None,
            }
        )
        with patch.object(
            requests.Session, "request", side_effect=[first, second]
        ) as mock_req:
            result = list(iter_user_entitlements(self._call()))
        assert len(result) == 2
        assert mock_req.call_args_list[1].kwargs["params"]["continuationToken"] == "c1"

    def test_graph_users_and_groups_follow_continuation_header(self) -> None:
        for iterator, key in [
            (iter_graph_users, "users"),
            (iter_graph_groups, "groups"),
        ]:
            first = _make_mock_response({"value": []})
            first.headers = {
                "Content-Type": "application/json",
                "x-ms-continuationtoken": "g2",
            }
            second = _make_mock_response({"value": []})
            second.headers = {"Content-Type": "application/json"}
            with patch.object(
                requests.Session, "request", side_effect=[first, second]
            ) as mock_req:
                list(iterator(self._call()))
            assert key in mock_req.call_args_list[0].kwargs["url"]
            params = mock_req.call_args_list[1].kwargs["params"]
            assert params["continuationToken"] == "g2"


class TestIdentitiesByIds:
    @staticmethod
    def _call() -> ApiCall:
        return get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")

    def test_keys_by_identity_id_and_sends_membership_mode(self) -> None:
        group = {
            **_make_identity_dict("g1"),
            "members": ["Microsoft.TeamFoundation.Identity;S-1-9-1"],
            "memberOf": [],
        }
        mock_response = _make_mock_response({"value": [group, None]})
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            result = get_identities_by_ids(
                self._call(),
                ["g1", "unknown"],
                query_membership=IdentityMembership.DIRECT,
            )
        params = mock_req.call_args.kwargs["params"]
        assert params["identityIds"] == "g1,unknown"
        assert params["queryMembership"] == "Direct"
        assert list(result) == ["g1"]
        assert result["g1"].members == ["Microsoft.TeamFoundation.Identity;S-1-9-1"]

    def test_default_membership_is_none(self) -> None:
        mock_response = _make_mock_response({"value": []})
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            assert get_identities_by_ids(self._call(), ["x"]) == {}
        assert mock_req.call_args.kwargs["params"]["queryMembership"] == "None"


class TestSubjectQuery:
    @staticmethod
    def _call() -> ApiCall:
        return get_vssps_api_call(get_session(pat=ACCESS_TOKEN), "myorg")

    def test_users_query_sends_kind_and_parses_live_shape(self) -> None:
        # Shape captured from a live organisation (anonymised).
        payload = {
            "count": 1,
            "value": [
                {
                    "subjectKind": "user",
                    "metaType": "member",
                    "directoryAlias": "x1",
                    "domain": "d",
                    "principalName": "x1@example.com",
                    "mailAddress": "x1@example.com",
                    "origin": "aad",
                    "originId": "o1",
                    "displayName": "Fred",
                    "descriptor": "aad.abc",
                }
            ],
        }
        mock_response = _make_mock_response(payload)
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            result = query_graph_users(self._call(), "Fred")
        assert mock_req.call_args.args[0] == "POST"
        assert mock_req.call_args.kwargs["json"] == {
            "query": "Fred",
            "subjectKind": ["User"],
        }
        assert result[0].descriptor == "aad.abc"

    def test_groups_query(self) -> None:
        payload = {
            "value": [
                {
                    "subjectKind": "group",
                    "principalName": "[P]\\Readers",
                    "displayName": "Readers",
                    "descriptor": "vssgp.x",
                }
            ]
        }
        mock_response = _make_mock_response(payload)
        with patch.object(
            requests.Session, "request", return_value=mock_response
        ) as mock_req:
            result = query_graph_groups(self._call(), "Readers")
        assert mock_req.call_args.kwargs["json"]["subjectKind"] == ["Group"]
        assert result[0].display_name == "Readers"
