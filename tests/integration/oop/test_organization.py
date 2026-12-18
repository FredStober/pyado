"""Integration tests for Organization OOP class."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import contextlib

import pytest

from pyado.oop import Organization, SecurityNamespace
from tests.integration.raw._support import _take, console


def test_organization(org: Organization) -> None:
    """Exercise Organization methods.

    Covers projects, graph groups, notifications, identities.
    """
    console.print("\n=== Organization ===")
    _ = org.api_call
    org.get_connection_data()
    with contextlib.suppress(Exception):
        org.get_my_profile()

    _take(org.iter_projects(), 5)
    org.list_projects()
    groups = _take(org.iter_graph_groups(), 3)
    org.list_graph_groups()
    _take(org.iter_notification_subscriptions(), 5)
    org.list_notification_subscriptions()
    if groups:
        descriptors = [g.descriptor for g in groups if g.descriptor][:3]
        if descriptors:
            org.get_identities(descriptors)


def test_security_namespaces_and_tokens(org: Organization) -> None:
    """Read ACLs through SecurityNamespace and the ``security_token`` properties."""
    console.print("\n=== Security namespaces ===")
    namespaces = org.list_security_namespaces()
    assert all(isinstance(ns, SecurityNamespace) for ns in namespaces)
    git = org.get_security_namespace("Git Repositories")
    project = _take(org.iter_projects(), 1)
    if not project:
        pytest.skip(reason="no project")
    repos = _take(project[0].repos.iter_repositories(), 1)
    if repos:
        git.get_acl(repos[0].security_token)
    pipelines = _take(project[0].pipelines.iter_pipelines(), 1)
    if pipelines:
        org.get_security_namespace("Build").get_acl(pipelines[0].security_token)
    environments = _take(project[0].pipelines.iter_environments(), 1)
    if environments:
        org.get_security_namespace("Environment").get_acl(
            environments[0].security_token
        )
    areas = project[0].boards.get_area_node(None)
    org.get_security_namespace("CSS").get_acl(areas.security_token)
    groups = _take(org.iter_graph_groups(), 2)
    if groups:
        descriptors = [g.descriptor for g in groups]
        identities = org.get_identities(descriptors)
        if identities:
            first = next(iter(identities.values()))
            org.get_identities_by_ids([first.id])
        org.list_group_members(descriptors[0])
        org.resolve_storage_keys(descriptors)
        org.query_graph_groups(groups[0].display_name[:4])
    org.query_graph_users("a")
