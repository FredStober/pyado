"""Tests for pyado.raw.boards.team_settings — team settings wrappers."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import Any
from unittest.mock import patch

import requests

from pyado.raw._core import ApiCall
from pyado.raw.boards.team_settings import (
    BugsBehavior,
    TeamSettingsPatch,
    WorkingDay,
    get_team_iterations,
    get_team_settings,
    patch_team_field_values,
    patch_team_settings,
)
from pyado.raw.boards.work_item import TeamFieldSettings, TeamFieldValue
from tests.conftest import _make_mock_response


class TestGetTeamSettings:
    @staticmethod
    def test_parses_live_shape(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "backlogIteration": {
                "id": "81aa24bd",
                "name": "ICS",
                "path": "",
                "url": "https://x/Iterations",
            },
            "bugsBehavior": "asRequirements",
            "workingDays": ["monday", "friday"],
            "backlogVisibilities": {"Microsoft.EpicCategory": True},
            "defaultIteration": {"id": "b2d5", "name": "Sprint 139"},
            "defaultIterationMacro": "@currentIteration",
            "url": "https://x/teamsettings",
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_team_settings(api_call)
        assert result.bugs_behavior == BugsBehavior.AS_REQUIREMENTS
        assert result.working_days == [WorkingDay.MONDAY, WorkingDay.FRIDAY]
        assert result.backlog_iteration is not None
        assert result.backlog_iteration.path is not None
        assert not result.backlog_iteration.path
        assert result.backlog_visibilities == {"Microsoft.EpicCategory": True}
        assert result.default_iteration_macro == "@currentIteration"


class TestPatchTeamSettings:
    @staticmethod
    def test_sends_only_set_fields(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response({"bugsBehavior": "asTasks"})
        patch_body = TeamSettingsPatch(
            bugs_behavior=BugsBehavior.AS_TASKS,
            working_days=[WorkingDay.MONDAY],
            default_iteration_macro="@currentIteration",
        )
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            result = patch_team_settings(api_call, patch_body)
        assert mock_req.call_args.args[0] == "PATCH"
        assert mock_req.call_args.kwargs["json"] == {
            "bugsBehavior": "asTasks",
            "workingDays": ["monday"],
            "defaultIterationMacro": "@currentIteration",
        }
        assert result.bugs_behavior == BugsBehavior.AS_TASKS


class TestGetTeamIterations:
    @staticmethod
    def test_returns_typed_iterations(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "count": 1,
            "value": [
                {
                    "id": "0f4a6eb4-fb50-4f44-9db2-fea1c37abc1a",
                    "name": "Sprint 72",
                    "path": "ICS\\Release 2023-1\\Sprint 72",
                    "attributes": {
                        "startDate": "2023-01-09T00:00:00Z",
                        "finishDate": "2023-01-27T00:00:00Z",
                        "timeFrame": "past",
                    },
                }
            ],
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_team_iterations(api_call)
        assert [i.name for i in result] == ["Sprint 72"]
        assert result[0].attributes is not None
        assert result[0].attributes.start_date is not None


class TestPatchTeamFieldValues:
    @staticmethod
    def test_sends_typed_body_and_returns_settings(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "defaultValue": "MyProject\\New",
            "values": [{"value": "MyProject\\New", "includeChildren": True}],
        }
        mock_resp = _make_mock_response(payload)
        settings = TeamFieldSettings(
            default_value="MyProject\\New",
            values=[TeamFieldValue(value="MyProject\\New", include_children=True)],
        )
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            result = patch_team_field_values(api_call, settings)
        assert mock_req.call_args.kwargs["json"] == payload
        assert isinstance(result, TeamFieldSettings)
        assert result.default_value == "MyProject\\New"
        assert result.values[0].include_children is True


class TestPartialBodies:
    @staticmethod
    def test_explicit_none_is_sent_as_null_but_unassigned_is_not(
        api_call: ApiCall,
    ) -> None:
        mock_resp = _make_mock_response({})
        patch_body = TeamSettingsPatch(default_iteration_macro=None)
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            patch_team_settings(api_call, patch_body)
        assert mock_req.call_args.kwargs["json"] == {"defaultIterationMacro": None}
