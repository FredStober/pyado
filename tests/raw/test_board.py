"""Tests for pyado.raw.boards.board — board configuration wrappers.

Payload shapes were captured from a live organisation (anonymised).
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import Any, ClassVar
from unittest.mock import patch

import requests

from pyado.raw._core import ApiCall
from pyado.raw.boards.board import (
    BoardColumn,
    BoardColumnType,
    BoardRow,
    CardField,
    CardSettings,
    get_board_columns,
    get_board_rows,
    get_boards,
    get_card_settings,
    put_board_columns,
    put_board_rows,
    put_card_settings,
)
from tests.conftest import _make_mock_response

_BOARD_ID = "a6dd0d97-b8df-4a00-9e9a-6eda3e503662"
_COLUMNS: list[dict[str, Any]] = [
    {
        "id": "6b219fba-c803-427a-8b7b-78efc4e39635",
        "name": "Proposed",
        "itemLimit": 0,
        "stateMappings": {"Issue": "Proposed", "Bug": "Proposed"},
        "columnType": "incoming",
    },
    {
        "id": "a356e297-f5cb-47ce-a1df-157f75f9276f",
        "name": "Fully Specified",
        "itemLimit": 5,
        "stateMappings": {"Requirement": "Fully Specified"},
        "isSplit": False,
        "description": "",
        "columnType": "inProgress",
    },
]


def _sent(mock_req: Any) -> Any:
    return mock_req.call_args.kwargs["json"]


class TestGetBoards:
    @staticmethod
    def test_returns_typed_boards(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "count": 2,
            "value": [
                {"id": _BOARD_ID, "name": "Requirements", "url": "https://x/1"},
                {"id": "2a0db210", "name": "Epics"},
            ],
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            result = get_boards(api_call)
        assert mock_req.call_args.kwargs["url"].split("?")[0].endswith("/work/boards")
        assert [b.name for b in result] == ["Requirements", "Epics"]
        assert result[1].url is None

    @staticmethod
    def test_returns_empty_when_no_value(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response({})
        with patch.object(requests.Session, "request", return_value=mock_resp):
            assert get_boards(api_call) == []


class TestGetBoardColumns:
    @staticmethod
    def test_returns_typed_columns(api_call: ApiCall) -> None:
        mock_resp = _make_mock_response({"count": 2, "value": _COLUMNS})
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            result = get_board_columns(api_call, _BOARD_ID)
        assert (
            mock_req.call_args.kwargs["url"]
            .split("?")[0]
            .endswith(f"/work/boards/{_BOARD_ID}/columns")
        )
        assert result[0].column_type == BoardColumnType.INCOMING
        assert result[0].is_split is None
        assert result[1].item_limit == 5
        assert result[1].state_mappings == {"Requirement": "Fully Specified"}


class TestPutBoardColumns:
    @staticmethod
    def test_sends_camel_case_without_nones(api_call: ApiCall) -> None:
        columns = [
            BoardColumn(
                id="c1",
                name="New",
                item_limit=3,
                state_mappings={"Bug": "New"},
                column_type=BoardColumnType.IN_PROGRESS,
            ),
            BoardColumn(name="Done", column_type=BoardColumnType.OUTGOING),
        ]
        mock_resp = _make_mock_response({"value": _COLUMNS})
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            result = put_board_columns(api_call, _BOARD_ID, columns)
        assert mock_req.call_args.args[0] == "PUT"
        assert _sent(mock_req) == [
            {
                "id": "c1",
                "name": "New",
                "itemLimit": 3,
                "stateMappings": {"Bug": "New"},
                "columnType": "inProgress",
            },
            {"name": "Done", "stateMappings": {}, "columnType": "outgoing"},
        ]
        assert len(result) == 2


class TestBoardRows:
    @staticmethod
    def test_default_lane_has_null_name_and_colour(api_call: ApiCall) -> None:
        payload: dict[str, Any] = {
            "count": 1,
            "value": [
                {
                    "id": "00000000-0000-0000-0000-000000000000",
                    "name": None,
                    "color": None,
                }
            ],
        }
        mock_resp = _make_mock_response(payload)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_board_rows(api_call, _BOARD_ID)
        assert result[0].name is None
        assert result[0].color is None

    @staticmethod
    def test_put_sends_rows(api_call: ApiCall) -> None:
        rows = [BoardRow(name="Expedite", color="ff0000")]
        mock_resp = _make_mock_response(
            {"value": [{"id": "r1", "name": "Expedite", "color": "ff0000"}]}
        )
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            result = put_board_rows(api_call, _BOARD_ID, rows)
        assert _sent(mock_req) == [{"name": "Expedite", "color": "ff0000"}]
        assert result[0].id == "r1"


class TestCardSettings:
    _PAYLOAD: ClassVar[dict[str, Any]] = {
        "cards": {
            "Bug": [
                {"fieldIdentifier": "System.Id"},
                {
                    "fieldIdentifier": "System.AssignedTo",
                    "displayFormat": "AvatarAndFullName",
                },
            ]
        }
    }

    def test_get_parses_cards(self, api_call: ApiCall) -> None:
        mock_resp = _make_mock_response(self._PAYLOAD)
        with patch.object(requests.Session, "request", return_value=mock_resp):
            result = get_card_settings(api_call, _BOARD_ID)
        assert result.cards["Bug"][1].display_format == "AvatarAndFullName"
        assert result.cards["Bug"][0].display_format is None

    def test_put_round_trips_the_body(self, api_call: ApiCall) -> None:
        settings = CardSettings(
            cards={
                "Bug": [
                    CardField(field_identifier="System.Id"),
                    CardField(
                        field_identifier="System.AssignedTo",
                        display_format="AvatarAndFullName",
                    ),
                ]
            }
        )
        mock_resp = _make_mock_response(self._PAYLOAD)
        with patch.object(
            requests.Session, "request", return_value=mock_resp
        ) as mock_req:
            result = put_card_settings(api_call, _BOARD_ID, settings)
        assert _sent(mock_req) == self._PAYLOAD
        assert result == settings
