"""Tests for SecurityNamespace, security/identity helpers and security tokens."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import Any
from unittest.mock import patch
from uuid import uuid4

import pytest

from pyado.oop import Area, Environment, Iteration, Pipeline, SecurityNamespace
from pyado.oop.boards._classification import _security_token
from pyado.raw import (
    AccessControlEntry,
    ClassificationNode,
    ClassificationNodeUrlType,
    EnvironmentInfo,
    IdentityMembership,
    NamespaceAcl,
    SecurityNamespaceAction,
    SecurityNamespaceInfo,
)
from tests.oop.conftest import (
    PROJECT_ID,
    REPO_ID,
    _api_call,
    _make_project,
    _make_repo,
    _make_service,
    _pipeline_info,
)

_GIT_NS = "2e9eb7ed-3c0a-47d4-87c1-0ffdd275fd87"


def _namespace_info(name: str = "Git Repositories", ns_id: str = _GIT_NS) -> Any:
    return SecurityNamespaceInfo(
        namespace_id=ns_id,
        name=name,
        actions=[SecurityNamespaceAction(bit=1, name="Administer")],
    )


class TestSecurityNamespace:
    def test_properties(self) -> None:
        svc = _make_service()
        ns = SecurityNamespace(svc.org, _namespace_info())
        assert ns.id == _GIT_NS
        assert ns.name == "Git Repositories"
        assert ns.actions == {"Administer": 1}
        assert ns.org is svc.org
        assert ns.info.name == "Git Repositories"

    def test_acl_methods_use_the_org_root_call(self) -> None:
        svc = _make_service()
        ns = SecurityNamespace(svc.org, _namespace_info())
        ace = AccessControlEntry(descriptor="d", allow=1, deny=0)
        acl = NamespaceAcl.model_validate({"token": "t", "inheritPermissions": False})
        with (
            patch("pyado.oop.core.security.raw.get_namespace_acl_info") as get,
            patch("pyado.oop.core.security.raw.post_namespace_acl") as post,
            patch("pyado.oop.core.security.raw.delete_namespace_acl") as delete,
        ):
            get.return_value = acl
            assert ns.get_acl("t", include_extended_info=True) is acl
            ns.set_acl("t", [ace], inherit_permissions=False)
            ns.delete_acl("t")
        root = svc.org.root_api_call
        assert str(get.call_args.args[0].url) == str(root.url)
        assert get.call_args.kwargs == {"include_extended_info": True}
        assert post.call_args.args[1:] == (_GIT_NS, "t", [ace])
        assert post.call_args.kwargs == {"inherit_permissions": False}
        assert delete.call_args.args[1:] == (_GIT_NS, "t")

    def test_root_call_has_no_apis_suffix(self) -> None:
        svc = _make_service()
        assert not str(svc.org.root_api_call.url).rstrip("/").endswith("_apis")
        assert str(svc.org.api_call.url).rstrip("/").endswith("_apis")


class TestOrganizationSecurity:
    def test_namespace_lookup_by_name_and_id_is_case_insensitive(self) -> None:
        svc = _make_service()
        infos = [_namespace_info("Build ", "b" * 8), _namespace_info()]
        with patch(
            "pyado.oop.organization.raw.iter_security_namespaces",
            side_effect=lambda _call: iter(infos),
        ):
            assert svc.org.get_security_namespace("build").id == "b" * 8
            assert svc.org.get_security_namespace(_GIT_NS.upper()).name == (
                "Git Repositories"
            )
            assert len(svc.org.list_security_namespaces()) == 2
            with pytest.raises(KeyError):
                svc.org.get_security_namespace("nope")

    def test_group_members_identity_and_query_helpers_delegate(self) -> None:
        svc = _make_service()
        org = svc.org
        with (
            patch("pyado.oop.organization.raw.iter_graph_memberships") as members,
            patch("pyado.oop.organization.raw.get_identities_by_ids") as by_ids,
            patch("pyado.oop.organization.raw.query_graph_users") as users,
            patch("pyado.oop.organization.raw.query_graph_groups") as groups,
            patch(
                "pyado.oop.organization.raw.get_identities_by_subject_descriptor"
            ) as keys,
            patch("pyado.oop.organization.raw.get_identities_by_descriptor") as subj,
        ):
            members.return_value = iter(["a", "b"])
            assert org.list_group_members("vssgp.x") == ["a", "b"]
            org.get_identities_by_ids(["i"])
            org.query_graph_users("fred")
            org.query_graph_groups("readers")
            org.resolve_storage_keys(["aad.1"])
            org.resolve_subject_descriptors(["Microsoft.TeamFoundation.Identity;S"])
        assert by_ids.call_args.kwargs == {
            "query_membership": IdentityMembership.DIRECT
        }
        assert users.call_args.args[1] == "fred"
        assert groups.call_args.args[1] == "readers"
        # the ACL helpers need the root call (they add ``_apis`` themselves)
        assert not str(keys.call_args.args[0].url).rstrip("/").endswith("_apis")
        assert not str(subj.call_args.args[0].url).rstrip("/").endswith("_apis")


class TestSecurityTokens:
    def test_repository_token(self) -> None:
        assert _make_repo().security_token == f"repoV2/{PROJECT_ID}/{REPO_ID}"

    def test_pipeline_token(self) -> None:
        pipeline = Pipeline(_make_project(), 7, "MyPipeline", _pipeline_info(7))
        assert pipeline.security_token == f"{PROJECT_ID}/7"

    def test_environment_token(self) -> None:
        info = EnvironmentInfo.model_validate(
            {
                "id": 9,
                "name": "prod",
                "createdBy": {"id": "a", "displayName": "A"},
                "lastModifiedBy": {"id": "a", "displayName": "A"},
                "project": {"id": str(PROJECT_ID), "name": "TestProject"},
            }
        )
        environment = Environment(_make_project(), _api_call(), info)
        assert environment.security_token == f"Environments/{PROJECT_ID}/9"


def _node(path: str | None, guid: str) -> ClassificationNode:
    return ClassificationNode.model_validate(
        {"id": 1, "identifier": guid, "name": "n", "path": path}
    )


class TestClassificationToken:
    def test_chain_of_ancestors(self) -> None:
        proj = _make_project()
        root, rel, leaf = (str(uuid4()) for _ in range(3))
        nodes = {None: _node(None, root), "Release": _node("Release", rel)}
        with patch(
            "pyado.oop.boards._classification.raw.get_classification_node",
            side_effect=lambda _api, path, **_kw: nodes[path],
        ):
            token = _security_token(
                proj, ClassificationNodeUrlType.ITERATIONS, "Release\\Sprint 1", leaf
            )
        prefix = "vstfs:///Classification/Node/"
        assert token == f"{prefix}{root}:{prefix}{rel}:{prefix}{leaf}"

    def test_root_node_is_just_the_root_guid(self) -> None:
        proj = _make_project()
        root = str(uuid4())
        with patch(
            "pyado.oop.boards._classification.raw.get_classification_node",
            return_value=_node(None, root),
        ):
            token = _security_token(proj, ClassificationNodeUrlType.AREAS, None, root)
        assert token == f"vstfs:///Classification/Node/{root}"

    def test_missing_guid_is_an_error(self) -> None:
        proj = _make_project()
        node = ClassificationNode.model_validate({"id": 1, "name": "n"})
        with (
            patch(
                "pyado.oop.boards._classification.raw.get_classification_node",
                return_value=node,
            ),
            pytest.raises(ValueError, match="no GUID"),
        ):
            _security_token(proj, ClassificationNodeUrlType.AREAS, None, None)

    def test_area_and_iteration_properties_use_the_helper(self) -> None:

        proj = _make_project()
        guid = str(uuid4())
        data = {
            "id": 1,
            "identifier": guid,
            "name": "A",
            "path": "\\TestProject\\A",
            "structureType": "area",
        }
        with patch(
            "pyado.oop.boards.area._security_token", return_value="area-token"
        ) as area_helper:
            area = Area(proj, ClassificationNode.model_validate(data))
            assert area.security_token == "area-token"
        assert area_helper.call_args.args[3] == guid
        with patch(
            "pyado.oop.boards.iteration._security_token", return_value="it-token"
        ) as it_helper:
            it = Iteration(proj, ClassificationNode.model_validate(data))
            assert it.security_token == "it-token"
        assert it_helper.call_args.args[1] == ClassificationNodeUrlType.ITERATIONS
