"""Tests for pyado.raw._core — _setup_session."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import requests
import requests.auth
from requests.adapters import HTTPAdapter

from pyado.exceptions import (
    AzureDevOpsAuthError,
    AzureDevOpsHttpError,
    AzureDevOpsServerError,
    AzureDevOpsThrottledError,
)
from pyado.raw._core import (
    UNSET,
    ApiCall,
    RetryPolicy,
    Unset,
    _batches,
    _BearerAuth,
    _is_login_redirect,
    _parse_retry_after,
    _setup_session,
    get_session,
    iter_pages,
    iter_skip_pages,
    mount_retries,
)

_BEARER_TOKEN = "my-token"


class TestSetupSession:
    def test_pat_sets_http_basic_auth(self) -> None:
        session = requests.Session()
        result = _setup_session(session, pat="my-pat")
        assert result is session
        assert isinstance(result.auth, requests.auth.HTTPBasicAuth)
        assert result.auth.password == "my-pat"  # pragma: allowlist secret

    def test_bearer_token_sets_bearer_auth(self) -> None:
        session = requests.Session()
        result = _setup_session(session, bearer_token=_BEARER_TOKEN)
        assert result is session
        assert isinstance(result.auth, _BearerAuth)

    def test_azure_credentials_sets_bearer_auth(self) -> None:
        session = requests.Session()
        credential = MagicMock()
        token_result = MagicMock()
        token_result.token = "azure-token"
        credential.get_token.return_value = token_result
        result = _setup_session(session, azure_credentials=credential)
        assert result is session
        assert isinstance(result.auth, _BearerAuth)
        credential.get_token.assert_called_once()

    def test_no_token_leaves_session_unconfigured(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("AZURE_DEVOPS_EXT_PAT", raising=False)
        session = requests.Session()
        result = _setup_session(session)
        assert result is session
        assert result.auth is None

    def test_env_pat_fallback(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("AZURE_DEVOPS_EXT_PAT", "env-pat")
        session = requests.Session()
        result = _setup_session(session)
        assert isinstance(result.auth, requests.auth.HTTPBasicAuth)
        assert result.auth.password == "env-pat"  # pragma: allowlist secret

    def test_sets_trust_env_false(self) -> None:
        session = requests.Session()
        session.trust_env = True
        _setup_session(session, pat="my-pat")
        assert session.trust_env is False


class TestTrustEnvOptIn:
    def test_trust_env_can_be_enabled(self) -> None:
        session = _setup_session(requests.Session(), pat="p", trust_env=True)
        assert session.trust_env is True

    def test_get_session_forwards_trust_env(self) -> None:
        assert get_session(pat="p").trust_env is False
        assert get_session(pat="p", trust_env=True).trust_env is True


def _status_response(status: int, body: dict[str, str] | None = None) -> MagicMock:
    response = MagicMock(spec=requests.Response)
    response.status_code = status
    response.headers = {"Content-Type": "application/json"}
    response.url = "https://dev.azure.com/org/"
    response.content = b"{}"
    response.json.return_value = body or {"message": "boom"}
    if status >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
    else:
        response.raise_for_status.return_value = None
    return response


class TestServerErrors:
    @pytest.mark.parametrize("status", [500, 502, 503, 504, 599])
    def test_5xx_raises_server_error(self, status: int) -> None:
        with pytest.raises(AzureDevOpsServerError) as exc_info:
            ApiCall._parse_response(_status_response(status))
        assert exc_info.value.status_code == status
        assert isinstance(exc_info.value, AzureDevOpsHttpError)

    def test_other_status_stays_plain_http_error(self) -> None:
        with pytest.raises(AzureDevOpsHttpError) as exc_info:
            ApiCall._parse_response(_status_response(418))
        assert type(exc_info.value) is AzureDevOpsHttpError

    @pytest.mark.parametrize("status", [502, 503, 504])
    def test_get_retries_transient_server_error(self, status: int) -> None:
        call = ApiCall(url="https://dev.azure.com/org/_apis/x")
        responses = [_status_response(status), _status_response(200, {"ok": "1"})]
        with patch.object(requests.Session, "request", side_effect=responses) as req:
            assert call.get() == {"ok": "1"}
        assert req.call_count == 2

    def test_get_gives_up_after_three_attempts(self) -> None:
        call = ApiCall(url="https://dev.azure.com/org/_apis/x")
        with (
            patch.object(
                requests.Session, "request", return_value=_status_response(503)
            ) as req,
            pytest.raises(AzureDevOpsServerError),
        ):
            call.get()
        assert req.call_count == 3

    def test_plain_500_is_not_retried(self) -> None:
        call = ApiCall(url="https://dev.azure.com/org/_apis/x")
        with (
            patch.object(
                requests.Session, "request", return_value=_status_response(500)
            ) as req,
            pytest.raises(AzureDevOpsServerError),
        ):
            call.get()
        assert req.call_count == 1

    def test_post_is_not_retried_on_503(self) -> None:
        call = ApiCall(url="https://dev.azure.com/org/_apis/x")
        with (
            patch.object(
                requests.Session, "request", return_value=_status_response(503)
            ) as req,
            pytest.raises(AzureDevOpsServerError),
        ):
            call.post(json={"a": 1})
        assert req.call_count == 1


class TestIsLoginRedirect:
    def _make_response(
        self,
        url: str = "https://login.microsoftonline.com/common/oauth2/authorize",
        content_type: str = "text/html; charset=utf-8",
        content: bytes = b"<!DOCTYPE html><html><title>Sign In</title></html>",
    ) -> MagicMock:
        resp = MagicMock(spec=requests.Response)
        resp.url = url
        resp.headers = {"Content-Type": content_type}
        resp.content = content
        return resp

    def test_all_conditions_true_returns_true(self) -> None:
        assert _is_login_redirect(self._make_response()) is True

    def test_non_login_url_returns_false(self) -> None:
        assert (
            _is_login_redirect(
                self._make_response(url="https://dev.azure.com/org/_apis/...")
            )
            is False
        )

    def test_non_html_content_type_returns_false(self) -> None:
        assert (
            _is_login_redirect(self._make_response(content_type="application/json"))
            is False
        )

    def test_no_login_markers_in_body_returns_false(self) -> None:
        assert _is_login_redirect(self._make_response(content=b"{}")) is False


class TestParseResponse:
    def test_login_redirect_raises_auth_error(self) -> None:
        response = MagicMock(spec=requests.Response)
        response.status_code = 200
        response.url = "https://login.microsoftonline.com/common/oauth2/authorize"
        response.headers = {"Content-Type": "text/html; charset=utf-8"}
        response.content = b"<!DOCTYPE html><html><title>Sign In</title></html>"
        response.raise_for_status = MagicMock()

        with pytest.raises(AzureDevOpsAuthError):
            ApiCall._parse_response(response)

    def _make_throttled_response(self, retry_after: str | None) -> MagicMock:
        response = MagicMock(spec=requests.Response)
        response.status_code = 429
        response.headers = (
            {"Retry-After": retry_after} if retry_after is not None else {}
        )
        response.json.return_value = {"message": "Rate limit exceeded"}
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
        return response

    def test_throttled_response_carries_retry_after_seconds(self) -> None:
        response = self._make_throttled_response(retry_after="30")

        with pytest.raises(AzureDevOpsThrottledError) as exc_info:
            ApiCall._parse_response(response)
        assert exc_info.value.retry_after_seconds == pytest.approx(30.0)
        assert exc_info.value.status_code == 429

    def test_throttled_response_without_retry_after_header(self) -> None:
        response = self._make_throttled_response(retry_after=None)

        with pytest.raises(AzureDevOpsThrottledError) as exc_info:
            ApiCall._parse_response(response)
        assert exc_info.value.retry_after_seconds is None


class TestBatches:
    def test_empty_input_yields_nothing(self) -> None:
        assert list(_batches([])) == []

    def test_oversized_item_gets_its_own_batch(self) -> None:
        assert list(_batches(["a", "b" * 50, "c"], max_chars=10)) == [
            ["a"],
            ["b" * 50],
            ["c"],
        ]

    def test_items_are_packed_up_to_the_limit(self) -> None:
        assert list(_batches(["aa", "bb", "cc", "dd"], max_chars=9)) == [
            ["aa", "bb", "cc"],
            ["dd"],
        ]


def _page(items: list[dict[str, int]], token: str | None = None) -> MagicMock:
    response = _status_response(200)
    response.json.return_value = {"value": items}
    response.headers = {"Content-Type": "application/json"}
    if token is not None:
        response.headers["x-ms-continuationtoken"] = token
    return response


class TestIterPages:
    _CALL_URL = "https://dev.azure.com/org/_apis/x"

    def test_follows_continuation_header_until_absent(self) -> None:
        call = ApiCall(url=self._CALL_URL)
        pages = [_page([{"id": 1}], "t1"), _page([{"id": 2}], "t2"), _page([{"id": 3}])]
        with patch.object(requests.Session, "request", side_effect=pages) as req:
            bodies = list(iter_pages(call, "things", parameters={"a": 1}))
        assert [b["value"] for b in bodies] == [[{"id": 1}], [{"id": 2}], [{"id": 3}]]
        sent = [c.kwargs["params"] for c in req.call_args_list]
        assert sent == [
            {"a": 1},
            {"a": 1, "continuationToken": "t1"},
            {"a": 1, "continuationToken": "t2"},
        ]

    def test_throttled_page_is_retried_alone_honouring_retry_after(self) -> None:
        call = ApiCall(url=self._CALL_URL)
        throttled = _status_response(429)
        throttled.headers = {"Retry-After": "7"}
        pages = [_page([{"id": 1}], "t1"), throttled, _page([{"id": 2}])]
        waits: list[float] = []
        with patch.object(requests.Session, "request", side_effect=pages) as req:
            bodies = list(iter_pages(call, "things", sleep=waits.append))
        assert len(bodies) == 2
        assert waits == [7.0]
        # page 1 was not fetched again: 1 + 2 requests for page 2
        assert req.call_count == 3

    def test_throttle_without_retry_after_backs_off_exponentially(self) -> None:
        call = ApiCall(url=self._CALL_URL)
        throttled = _status_response(429)
        throttled.headers = {}
        pages = [throttled, throttled, _page([{"id": 1}])]
        waits: list[float] = []
        with patch.object(requests.Session, "request", side_effect=pages):
            list(iter_pages(call, "things", sleep=waits.append))
        assert waits == [1.0, 2.0]

    def test_gives_up_with_the_throttle_error(self) -> None:
        call = ApiCall(url=self._CALL_URL)
        throttled = _status_response(429)
        throttled.headers = {}
        with (
            patch.object(requests.Session, "request", return_value=throttled),
            pytest.raises(AzureDevOpsThrottledError),
        ):
            list(iter_pages(call, "things", sleep=lambda _s: None))

    def test_wait_is_capped(self) -> None:
        call = ApiCall(url=self._CALL_URL)
        throttled = _status_response(429)
        throttled.headers = {"Retry-After": "86400"}
        waits: list[float] = []
        with patch.object(
            requests.Session, "request", side_effect=[throttled, _page([])]
        ):
            list(iter_pages(call, "things", sleep=waits.append))
        assert waits == [60.0]


class TestIterSkipPages:
    _CALL_URL = "https://dev.azure.com/org/_apis/x"

    def test_advances_skip_until_an_empty_page(self) -> None:
        call = ApiCall(url=self._CALL_URL)
        pages = [_page([{"id": 1}, {"id": 2}]), _page([{"id": 3}]), _page([])]
        with patch.object(requests.Session, "request", side_effect=pages) as req:
            bodies = list(iter_skip_pages(call, "things", page_size=2))
        assert [len(b["value"]) for b in bodies] == [2, 1]
        sent = [
            (c.kwargs["params"]["$top"], c.kwargs["params"]["$skip"])
            for c in req.call_args_list
        ]
        assert sent == [(2, 0), (2, 2), (2, 3)]

    def test_stops_when_the_server_ignores_the_offset(self) -> None:
        call = ApiCall(url=self._CALL_URL)
        same = _page([{"id": 1}])
        with patch.object(requests.Session, "request", return_value=same) as req:
            bodies = list(iter_skip_pages(call, "things"))
        assert len(bodies) == 1
        assert req.call_count == 2

    def test_custom_parameter_names(self) -> None:
        call = ApiCall(url=self._CALL_URL)
        with patch.object(requests.Session, "request", return_value=_page([])) as req:
            assert (
                list(
                    iter_skip_pages(
                        call,
                        "t",
                        top_name="searchCriteria.$top",
                        skip_name="searchCriteria.$skip",
                    )
                )
                == []
            )
        assert req.call_args.kwargs["params"] == {
            "searchCriteria.$top": 100,
            "searchCriteria.$skip": 0,
        }

    def test_non_dict_body_ends_the_listing(self) -> None:
        call = ApiCall(url=self._CALL_URL)
        response = _page([])
        response.json.return_value = ["not", "a", "dict"]
        with patch.object(requests.Session, "request", return_value=response):
            assert list(iter_skip_pages(call, "t")) == []


class TestIterPagesLastAttempt:
    def test_page_that_succeeds_on_the_final_attempt(self) -> None:
        call = ApiCall(url="https://dev.azure.com/org/_apis/x")
        throttled = _status_response(429)
        throttled.headers = {"Retry-After": "0"}
        pages = [throttled, throttled, throttled, _page([{"id": 1}])]
        with patch.object(requests.Session, "request", side_effect=pages):
            bodies = list(iter_pages(call, "things", sleep=lambda _s: None))
        assert bodies[0]["value"] == [{"id": 1}]


class TestUnsetSentinel:
    def test_unset_is_a_singleton_that_prints_nicely(self) -> None:
        assert repr(UNSET) == "UNSET"
        assert isinstance(UNSET, Unset)


class TestRetryPolicy:
    @staticmethod
    def _retry(session: requests.Session) -> Any:
        adapter = session.get_adapter("https://dev.azure.com/org/_apis/x")
        assert isinstance(adapter, HTTPAdapter)
        return adapter.max_retries

    def test_mount_retries_configures_a_429_only_retry(self) -> None:
        session = mount_retries(
            requests.Session(),
            RetryPolicy(max_retries=4, backoff_factor=1.5, max_delay=20.0),
        )
        retry = self._retry(session)
        assert retry.total == 4
        assert retry.backoff_factor == pytest.approx(1.5)
        assert retry.respect_retry_after_header is True
        assert retry.raise_on_status is False
        assert retry.status_forcelist == (429,)

    def test_429_is_retried_for_every_method_and_5xx_never_by_urllib3(self) -> None:
        retry = self._retry(mount_retries(requests.Session(), RetryPolicy()))
        assert retry.is_retry("POST", 429, has_retry_after=True)
        assert retry.is_retry("PATCH", 429)
        assert retry.is_retry("GET", 429)
        assert not retry.is_retry("GET", 503)
        assert not retry.is_retry("POST", 503)

    def test_read_errors_are_not_replayed(self) -> None:
        retry = self._retry(mount_retries(requests.Session(), RetryPolicy()))
        assert retry.read == 0

    def test_retry_after_is_capped_where_urllib3_supports_it(self) -> None:
        retry = self._retry(
            mount_retries(requests.Session(), RetryPolicy(max_delay=12.0))
        )
        assert getattr(retry, "retry_after_max", 12.0) == pytest.approx(12.0)

    def test_unsupported_retry_after_max_is_skipped(self) -> None:
        with patch("pyado.raw._core.inspect.signature") as mock_sig:
            mock_sig.return_value.parameters = {"total": None}
            session = mount_retries(requests.Session(), RetryPolicy(max_retries=2))
        assert self._retry(session).total == 2


class TestRetryAfterParsing:
    def test_seconds(self) -> None:
        assert _parse_retry_after("7") == pytest.approx(7.0)

    def test_http_date_in_the_future(self) -> None:
        future = datetime.now(UTC) + timedelta(seconds=90)
        wait = _parse_retry_after(format_datetime(future, usegmt=True))
        assert wait is not None
        assert 80 < wait <= 90

    def test_http_date_in_the_past_is_zero(self) -> None:
        assert _parse_retry_after("Wed, 21 Oct 2015 07:28:00 GMT") == pytest.approx(0)

    def test_naive_http_date_is_taken_as_utc(self) -> None:
        with patch(
            "pyado.raw._core.parsedate_to_datetime",
            return_value=datetime(2015, 10, 21, 7, 28),  # ruff: ignore[call-datetime-without-tzinfo]
        ):
            assert _parse_retry_after("x") == pytest.approx(0)

    @pytest.mark.parametrize("value", [None, "", "soon"])
    def test_absent_or_garbage(self, value: str | None) -> None:
        assert _parse_retry_after(value) is None

    def test_throttled_error_carries_http_date_wait(self) -> None:
        response = _status_response(429)
        future = datetime.now(UTC) + timedelta(seconds=30)
        response.headers = {"Retry-After": format_datetime(future, usegmt=True)}
        with pytest.raises(AzureDevOpsThrottledError) as exc_info:
            ApiCall._parse_response(response)
        assert exc_info.value.retry_after_seconds is not None
        assert 20 < exc_info.value.retry_after_seconds <= 30


class TestRawLoginRedirect:
    def test_raw_download_of_a_sign_in_page_raises_auth_error(self) -> None:
        response = MagicMock(spec=requests.Response)
        response.status_code = 200
        response.url = "https://login.microsoftonline.com/common/oauth2/authorize"
        response.headers = {"Content-Type": "text/html; charset=utf-8"}
        response.content = b"<!DOCTYPE html><html><title>Sign In</title></html>"
        response.raise_for_status = MagicMock()
        with pytest.raises(AzureDevOpsAuthError):
            ApiCall._parse_response(response, raw=True)
