"""Unit tests that pin method, URL, query and body of wiki, board and agent calls."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import Any
from unittest.mock import MagicMock, patch
from uuid import UUID

import requests

from pyado.raw import (
    ApiCall,
    BoardColumn,
    BoardRow,
    CardSettings,
    CheckSuiteAction,
    CheckSuiteUpdateRequest,
    delete_wiki_page,
    delete_work_item_attachment,
    get_agent_pool,
    get_agent_pool_api_call,
    get_agent_queue,
    get_board_columns,
    get_board_rows,
    get_boards,
    get_card_settings,
    get_wiki_page,
    get_wiki_page_attachments,
    get_wiki_pages,
    has_agent_pool_permissions,
    iter_agent_queues,
    iter_agents,
    iter_wikis,
    patch_check_suite,
    put_board_columns,
    put_board_rows,
    put_card_settings,
    put_wiki_page,
)
from tests.conftest import _make_mock_response

_WIKI = UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
_PAGE = {"id": 1, "path": "/Home", "content": "x", "eTag": ["3"]}


def _url(mock_req: MagicMock) -> str:
    """Return the URL of the last request.

    Returns:
        The URL as a string.
    """
    return str(mock_req.call_args.kwargs["url"])


def _params(mock_req: MagicMock) -> dict[str, Any]:
    """Return the query parameters of the last request.

    Returns:
        The query parameters (empty when there are none).
    """
    return dict(mock_req.call_args.kwargs.get("params") or {})


def _call(payload: Any = None) -> Any:
    """Patch ``Session.request`` with a canned response.

    Returns:
        The patcher; its ``as`` value is the request mock.
    """
    return patch.object(
        requests.Session, "request", return_value=_make_mock_response(payload)
    )


class TestWikiShapes:
    """URL, query and body of the wiki calls."""

    @staticmethod
    def test_list_wikis(api_call: ApiCall) -> None:
        with _call({"value": []}) as req:
            assert list(iter_wikis(api_call)) == []
        assert req.call_args.args[0] == "GET"
        assert _url(req).endswith("/wiki/wikis")

    @staticmethod
    def test_get_page_sends_path_and_content_flag(api_call: ApiCall) -> None:
        with _call(_PAGE) as req:
            get_wiki_page(api_call, _WIKI, "/My Page", include_content=False)
        assert req.call_args.args[0] == "GET"
        assert _url(req).endswith(f"/wiki/wikis/{_WIKI}/pages")
        params = _params(req)
        assert params["path"] == "/My Page"
        assert str(params["includeContent"]).lower() == "false"

    @staticmethod
    def test_put_page_sends_content_and_etag(api_call: ApiCall) -> None:
        with _call(_PAGE) as req:
            put_wiki_page(api_call, _WIKI, "/Home", "# hi", version=3)
        assert req.call_args.args[0] == "PUT"
        assert _url(req).endswith(f"/wiki/wikis/{_WIKI}/pages")
        assert _params(req)["path"] == "/Home"
        assert req.call_args.kwargs["json"] == {"content": "# hi"}
        assert req.call_args.kwargs["headers"]["If-Match"] == '"3"'

    @staticmethod
    def test_delete_page(api_call: ApiCall) -> None:
        with _call(_PAGE) as req:
            delete_wiki_page(api_call, _WIKI, "/Home", version=3)
        assert req.call_args.args[0] == "DELETE"
        assert _params(req)["path"] == "/Home"
        assert req.call_args.kwargs["headers"]["If-Match"] == '"3"'

    @staticmethod
    def test_attachments(api_call: ApiCall) -> None:
        with _call({"value": []}) as req:
            get_wiki_page_attachments(api_call, _WIKI, 9)
        assert _url(req).endswith(f"/wiki/wikis/{_WIKI}/pages/9/attachments")

    @staticmethod
    def test_pages_recursion_level(api_call: ApiCall) -> None:
        with _call({"value": []}) as req:
            get_wiki_pages(api_call, _WIKI, recursion_level=4)
        assert _url(req).endswith(f"/wiki/wikis/{_WIKI}/pages")
        assert str(_params(req)["recursionLevel"]) == "4"


class TestBoardShapes:
    """URL and body of the board calls."""

    @staticmethod
    def test_reads(api_call: ApiCall) -> None:
        with _call({"value": []}) as req:
            get_boards(api_call)
            assert _url(req).endswith("/work/boards")
            get_board_columns(api_call, "b1")
            assert _url(req).endswith("/work/boards/b1/columns")
            get_board_rows(api_call, "b1")
            assert _url(req).endswith("/work/boards/b1/rows")
        with _call({"cards": {}}) as req:
            get_card_settings(api_call, "b1")
        assert _url(req).endswith("/work/boards/b1/cardsettings")

    @staticmethod
    def test_column_put_body(api_call: ApiCall) -> None:
        column = BoardColumn.model_validate(
            {"name": "Doing", "itemLimit": 3, "columnType": "inProgress"}
        )
        with _call({"value": []}) as req:
            put_board_columns(api_call, "b1", [column])
        assert req.call_args.args[0] == "PUT"
        assert _url(req).endswith("/work/boards/b1/columns")
        body = req.call_args.kwargs["json"]
        assert body[0]["name"] == "Doing"
        assert body[0]["itemLimit"] == 3

    @staticmethod
    def test_row_and_card_put_bodies(api_call: ApiCall) -> None:
        with _call({"value": []}) as req:
            put_board_rows(api_call, "b1", [BoardRow(name="Lane")])
        assert _url(req).endswith("/work/boards/b1/rows")
        assert req.call_args.kwargs["json"][0]["name"] == "Lane"
        with _call({"cards": {}}) as req:
            put_card_settings(api_call, "b1", CardSettings())
        assert req.call_args.args[0] == "PUT"
        assert _url(req).endswith("/work/boards/b1/cardsettings")
        assert req.call_args.kwargs["json"] == {"cards": {}}


class TestAgentShapes:
    """URL of the agent calls."""

    @staticmethod
    def test_pool_and_agents(api_call: ApiCall) -> None:
        with _call({"id": 4, "name": "p"}) as req:
            get_agent_pool(api_call, 4)
        assert _url(req).endswith("/distributedtask/pools/4")
        with _call({"value": []}) as req:
            list(iter_agents(get_agent_pool_api_call(api_call, 4)))
        assert _url(req).endswith("/distributedtask/pools/4/agents")

    @staticmethod
    def test_queues(api_call: ApiCall) -> None:
        with _call({"value": []}) as req:
            list(iter_agent_queues(api_call))
        assert _url(req).endswith("/distributedtask/queues")
        with _call({"id": 2, "name": "q", "pool": {"id": 4, "name": "p"}}) as req:
            get_agent_queue(api_call, 2)
        assert _url(req).endswith("/distributedtask/queues/2")


class TestSevenTwoPreviewShapes:
    """Routes that only exist as ``7.2-preview``; the version is the contract."""

    @staticmethod
    def test_pool_permissions(api_call: ApiCall) -> None:
        with _call(payload=True) as req:
            assert has_agent_pool_permissions(api_call, 4, 17) is True
        assert req.call_args.args[0] == "GET"
        assert _url(req).endswith("/distributedtask/pools/4/permissions/17")
        assert _params(req)["api-version"] == "7.2-preview.1"

    @staticmethod
    def test_delete_attachment(api_call: ApiCall) -> None:
        attachment_id = "11111111-2222-3333-4444-555555555555"
        payload = {
            "attachment": {
                "id": attachment_id,
                "url": f"https://dev.azure.com/org/_apis/wit/attachments/{attachment_id}",
            },
            "affectedWorkItems": [{"id": 7}],
        }
        with _call(payload) as req:
            result = delete_work_item_attachment(api_call, attachment_id)
        assert req.call_args.args[0] == "DELETE"
        assert _url(req).endswith(f"/wit/attachments/{attachment_id}")
        assert _params(req)["api-version"] == "7.2-preview.4"
        assert result.attachment is not None
        assert [w.id for w in result.affected_work_items] == [7]

    @staticmethod
    def test_patch_check_suite(api_call: ApiCall) -> None:
        payload = {
            "id": "s1",
            "status": "running",
            "checkRuns": [{"id": "c1", "status": "rerunning"}],
        }
        with _call(payload) as req:
            result = patch_check_suite(
                api_call,
                "s1",
                CheckSuiteUpdateRequest(action=CheckSuiteAction.RERUN, check_id="c1"),
            )
        assert req.call_args.args[0] == "PATCH"
        assert _url(req).endswith("/pipelines/checks/runs/s1")
        assert _params(req)["api-version"] == "7.2-preview.1"
        assert req.call_args.kwargs["json"] == {"action": 0, "checkId": "c1"}
        assert result.check_runs[0].status == "rerunning"
