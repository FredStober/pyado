"""Integration tests for team endpoints."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from uuid import UUID, uuid4

import pytest

from pyado import raw
from tests.integration.raw._support import console


def test_teams_read(
    org_api_call: raw.ApiCall,
    project_api_call: raw.ApiCall,
    project_name: str,
) -> None:
    """List teams, members, iterations, and dashboards."""
    console.print("\n=== TEAMS (read) ===")
    teams = list(raw.iter_teams(org_api_call, project_name))
    assert teams == raw.list_teams(org_api_call, project_name)
    if not teams:
        pytest.skip(reason="no teams")

    team = teams[0]
    raw.get_team(org_api_call, project_name, team.name)

    # Team-scoped API call: {org}/{project}/{team_name}/_apis
    proj_base = project_api_call.url.unicode_string().rstrip("/").removesuffix("/_apis")
    team_api_call = raw.ApiCall(
        session=org_api_call.session,
        url=f"{proj_base}/{team.name}/_apis",
    )

    members = list(raw.iter_team_members(org_api_call, project_name, team.id))
    assert members == raw.list_team_members(org_api_call, project_name, team.id)
    list(raw.get_team_field_values(team_api_call))

    # Team iteration write path on an iteration node created by this test, so
    # the team's real iterations are never removed or re-added.
    node_name = f"pyado-it-iter-{uuid4().hex[:6]}"
    node = raw.post_classification_node(
        project_api_call,
        raw.ClassificationNodeRequest(name=node_name),
        node_type=raw.ClassificationNodeUrlType.ITERATIONS,
    )
    try:
        assert node.identifier
        iter_uuid = UUID(node.identifier)
        raw.post_team_iteration(team_api_call, iter_uuid)
        assert iter_uuid in {i.id for i in raw.list_sprint_iterations(team_api_call)}
        raw.delete_team_iteration(team_api_call, iter_uuid)
    finally:
        raw.delete_classification_node(
            project_api_call,
            node_name,
            node_type=raw.ClassificationNodeUrlType.ITERATIONS,
        )

    dashboards = list(raw.iter_dashboards(team_api_call))
    assert dashboards == raw.list_dashboards(team_api_call)
    if dashboards:
        dash = dashboards[0]
        dashboard_api_call = raw.get_dashboard_api_call(team_api_call, dash.id)
        if dashboard_api_call:
            raw.get_dashboard(dashboard_api_call)
