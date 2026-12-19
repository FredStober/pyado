"""Tests for pyado.raw.core.security — namespace ACL wrappers."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import Any
from unittest.mock import patch
from uuid import UUID

import pytest
import requests

from pyado.raw._core import ApiCall
from pyado.raw.core.security import (
    AccessControlEntry,
    delete_namespace_acl,
    get_identities_by_descriptor,
    get_identities_by_subject_descriptor,
    get_namespace_acl,
    get_namespace_acl_info,
    get_namespace_actions,
    get_namespace_names,
    iter_security_namespaces,
    make_build_token,
    make_classification_node_token,
    make_environment_token,
    make_git_repo_token,
    parse_classification_node_token,
    post_namespace_acl,
)
from tests.conftest import _make_mock_response

_NS_ID = "2e9eb7ed-3c0a-47d4-87c1-0ffdd275fd87"
_TOKEN = "repoV2/proj-guid/repo-guid"
_DESCRIPTOR = "aad.dXNlcjEyMw=="
_STORAGE_KEY = "Microsoft.TeamFoundation.Identity;S-1-9-1234"
_SUBJECT_DESC = "aad.dXNlcjEyMw"


class TestGetNamespaceNames:
    @staticmethod
    def test_returns_name_to_guid_map(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "value": [
                {"name": "Git Repositories", "namespaceId": _NS_ID},
                {"name": "Build", "namespaceId": "build-ns-guid"},
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_namespace_names(api_call)
        assert result["git repositories"] == _NS_ID
        assert result["build"] == "build-ns-guid"

    @staticmethod
    def test_skips_entries_missing_name_or_guid(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "value": [
                {"name": "Valid", "namespaceId": _NS_ID},
                {"name": "NoGuid"},
                {"namespaceId": "no-name-guid"},
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_namespace_names(api_call)
        assert len(result) == 1
        assert "valid" in result

    @staticmethod
    def test_returns_empty_when_no_response(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response(None)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_namespace_names(api_call)
        assert result == {}


class TestGetNamespaceActions:
    @staticmethod
    def test_returns_name_to_bit_map(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "value": [
                {
                    "actions": [
                        {"name": "GenericRead", "bit": 1},
                        {"name": "ForcePush", "bit": 8},
                    ]
                }
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_namespace_actions(api_call, _NS_ID)
        assert result["GenericRead"] == 1
        assert result["ForcePush"] == 8

    @staticmethod
    def test_normalises_upper_snake_to_pascal(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "value": [
                {
                    "actions": [
                        {"name": "GENERIC_READ", "bit": 1},
                        {"name": "WORK_ITEM_DELETE", "bit": 4},
                    ]
                }
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_namespace_actions(api_call, _NS_ID)
        assert result["GenericRead"] == 1
        assert result["WorkItemDelete"] == 4

    @staticmethod
    def test_returns_empty_when_no_ns_list(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {"value": []}
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_namespace_actions(api_call, _NS_ID)
        assert result == {}


class TestGetIdentitiesBySubjectDescriptor:
    @staticmethod
    def test_returns_subject_to_storage_key_map(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "value": [
                {
                    "subjectDescriptor": _SUBJECT_DESC,
                    "descriptor": _STORAGE_KEY,
                }
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_identities_by_subject_descriptor(api_call, [_SUBJECT_DESC])
        assert result[_SUBJECT_DESC] == _STORAGE_KEY

    @staticmethod
    def test_skips_items_missing_fields(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "value": [
                {"subjectDescriptor": _SUBJECT_DESC},
                {"descriptor": _STORAGE_KEY},
                {},
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_identities_by_subject_descriptor(api_call, [_SUBJECT_DESC])
        assert result == {}

    @staticmethod
    def test_returns_empty_when_no_descriptors(api_call: ApiCall) -> None:
        result = get_identities_by_subject_descriptor(api_call, [])
        assert result == {}


class TestGetIdentitiesByDescriptor:
    @staticmethod
    def test_returns_storage_key_to_subject_map(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "value": [
                {
                    "descriptor": _STORAGE_KEY,
                    "subjectDescriptor": _SUBJECT_DESC,
                }
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_identities_by_descriptor(api_call, [_STORAGE_KEY])
        assert result[_STORAGE_KEY] == _SUBJECT_DESC

    @staticmethod
    def test_skips_items_missing_fields(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "value": [
                {"descriptor": _STORAGE_KEY},
                {"subjectDescriptor": _SUBJECT_DESC},
                {},
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_identities_by_descriptor(api_call, [_STORAGE_KEY])
        assert result == {}

    @staticmethod
    def test_returns_empty_when_no_keys(api_call: ApiCall) -> None:
        result = get_identities_by_descriptor(api_call, [])
        assert result == {}


class TestGetNamespaceAcl:
    @staticmethod
    def test_returns_ace_entries(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "value": [
                {
                    "acesDictionary": {
                        _DESCRIPTOR: {
                            "descriptor": _DESCRIPTOR,
                            "allow": 3,
                            "deny": 0,
                        }
                    }
                }
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_namespace_acl(api_call, _NS_ID, _TOKEN)
        assert len(result) == 1
        assert isinstance(result[0], AccessControlEntry)
        assert result[0].descriptor == _DESCRIPTOR
        assert result[0].allow == 3
        assert result[0].deny == 0

    @staticmethod
    def test_returns_empty_when_no_response(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response(None)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_namespace_acl(api_call, _NS_ID, _TOKEN)
        assert result == []

    @staticmethod
    def test_returns_empty_when_empty_value(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {"value": []}
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_namespace_acl(api_call, _NS_ID, _TOKEN)
        assert result == []


class TestGetNamespaceAclInfo:
    @staticmethod
    def test_exposes_inherit_flag_and_extended_info(api_call: ApiCall) -> None:
        # Shape captured from a live organisation (git namespace, project token).
        payload: dict[str, Any] = {
            "value": [
                {
                    "inheritPermissions": False,
                    "token": _TOKEN,
                    "acesDictionary": {
                        _DESCRIPTOR: {
                            "descriptor": _DESCRIPTOR,
                            "allow": 2,
                            "deny": 0,
                            "extendedInfo": {"effectiveAllow": 2},
                        }
                    },
                    "includeExtendedInfo": True,
                }
            ]
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            result = get_namespace_acl_info(
                api_call, _NS_ID, _TOKEN, include_extended_info=True
            )
        assert mock_req.call_args.kwargs["params"]["includeExtendedInfo"] == "true"
        assert result is not None
        assert result.inherit_permissions is False
        assert result.token == _TOKEN
        assert result.aces[0].extended_info is not None
        assert result.aces[0].extended_info.effective_allow == 2

    @staticmethod
    def test_returns_none_without_acl(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response({"value": []})
        with patch.object(requests.Session, "request", return_value=mock_resp):
            assert get_namespace_acl_info(api_call, _NS_ID, _TOKEN) is None

    @staticmethod
    def test_inherit_defaults_to_true(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {"value": [{"acesDictionary": {}}]}
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_namespace_acl_info(api_call, _NS_ID, _TOKEN)
        assert result is not None
        assert result.inherit_permissions is True
        assert result.token == _TOKEN
        assert result.aces == []


class TestPostNamespaceAcl:
    @staticmethod
    def test_sends_two_requests_when_aces_present(api_call: ApiCall) -> None:
        aces = [AccessControlEntry(descriptor=_DESCRIPTOR, allow=3, deny=0)]
        mock_resp = _make_mock_response(None)
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            post_namespace_acl(api_call, _NS_ID, _TOKEN, aces)
        assert mock_req.call_count == 2

    @staticmethod
    def test_sends_one_request_when_no_aces(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response(None)
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            post_namespace_acl(api_call, _NS_ID, _TOKEN, [])
        assert mock_req.call_count == 1


class TestDeleteNamespaceAcl:
    @staticmethod
    def test_sends_delete_request(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response(None)
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            delete_namespace_acl(api_call, _NS_ID, _TOKEN)
        assert mock_req.call_args.args[0] == "DELETE"


class TestTokenBuilders:
    def test_git_repo_token(self) -> None:
        assert make_git_repo_token("p") == "repoV2/p"
        assert make_git_repo_token("p", "r") == "repoV2/p/r"

    def test_git_repo_token_uuid(self) -> None:
        pid = UUID(int=1)
        assert make_git_repo_token(pid) == f"repoV2/{pid}"

    def test_build_token(self) -> None:
        assert make_build_token("p") == "p"
        assert make_build_token("p", 7) == "p/7"

    def test_environment_token(self) -> None:
        assert make_environment_token("p") == "Environments/p"
        assert make_environment_token("p", 3) == "Environments/p/3"

    def test_classification_node_token(self) -> None:
        prefix = "vstfs:///Classification/Node/"
        assert make_classification_node_token("a") == f"{prefix}a"
        assert make_classification_node_token("a", "b") == f"{prefix}a:{prefix}b"

    def test_classification_node_token_empty(self) -> None:
        with pytest.raises(ValueError, match="At least one"):
            make_classification_node_token()

    def test_parse_classification_node_token_roundtrip(self) -> None:
        token = make_classification_node_token("a", "b")
        assert parse_classification_node_token(token) == ["a", "b"]

    def test_parse_classification_node_token_other(self) -> None:
        assert parse_classification_node_token("repoV2/p/r") is None


class TestIdentityBatching:
    @staticmethod
    def test_subject_descriptor_lookup_is_split_for_long_lists(
        api_call: ApiCall,
    ) -> None:
        subjects = [f"aad.{i:04d}" + "y" * 90 for i in range(200)]
        mock_resp = _make_mock_response({"value": []})
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            get_identities_by_subject_descriptor(api_call, subjects)
        assert mock_req.call_count > 1
        for call in mock_req.call_args_list:
            assert len(call.kwargs["params"]["subjectDescriptors"]) <= 6000

    @staticmethod
    def test_storage_key_lookup_is_split_for_long_lists(api_call: ApiCall) -> None:
        keys = [
            f"Microsoft.TeamFoundation.Identity;S-1-9-{i}" + "z" * 80
            for i in range(200)
        ]
        mock_resp = _make_mock_response({"value": []})
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            get_identities_by_descriptor(api_call, keys)
        assert mock_req.call_count > 1


class TestIterSecurityNamespaces:
    @staticmethod
    def test_parses_live_shape(api_call: ApiCall) -> None:
        # Captured from a live organisation: 63 namespaces, extra fields ignored.
        payload: dict[str, Any] = {
            "count": 1,
            "value": [
                {
                    "namespaceId": _NS_ID,
                    "name": "Git Repositories",
                    "displayName": "Git Repositories",
                    "separatorValue": "/",
                    "elementLength": -1,
                    "writePermission": 8192,
                    "readPermission": 2,
                    "dataspaceCategory": "Git",
                    "actions": [
                        {
                            "bit": 1,
                            "name": "Administer",
                            "displayName": "Administer",
                            "namespaceId": "0" * 8,
                        }
                    ],
                    "isRemotable": True,
                }
            ],
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = list(iter_security_namespaces(api_call))
        assert result[0].name == "Git Repositories"
        assert result[0].read_permission == 2
        assert result[0].actions[0].bit == 1

    @staticmethod
    def test_empty_response(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response(None)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            assert list(iter_security_namespaces(api_call)) == []
