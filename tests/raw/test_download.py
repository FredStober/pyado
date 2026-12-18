"""Tests for pyado.raw.core.download."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from unittest.mock import MagicMock, patch

import pytest
import requests

from pyado.raw import get_ado_url_bytes, get_ado_url_content
from tests.conftest import _make_mock_response


def test_downloads_bytes_from_ado_host() -> None:
    """Fetches bytes from an Azure DevOps host with the given session."""
    response = _make_mock_response()
    response.content = b"PNG"
    with patch.object(requests.Session, "request", return_value=response) as m:
        data = get_ado_url_bytes(
            requests.Session(), "https://dev.azure.com/o/p/_apis/wit/attachments/x"
        )
    assert data == b"PNG"
    assert m.call_args.kwargs["url"] == (
        "https://dev.azure.com/o/p/_apis/wit/attachments/x"
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example.com/x.png",
        "https://dev.azure.com.evil.example.com/x",
        "http://dev.azure.com/o/x",
        "file:///etc/passwd",
        "https://evil.westeurope.cloudapp.azure.com/x.png",
        "https://dev.azure.com@evil.example.com/x",
        "https://user:pw@dev.azure.com/x",  # pragma: allowlist secret
        "https://dev.azure.com:8443/x",
        "https://dev.azure.com:bad/x",
    ],
)
def test_rejects_foreign_or_insecure_urls(url: str) -> None:
    """Refuses non-https and non-Azure DevOps hosts before any request."""
    session = MagicMock(spec=requests.Session)
    with pytest.raises(ValueError, match="Refusing"):
        get_ado_url_bytes(session, url)
    session.request.assert_not_called()


@pytest.mark.parametrize(
    "url",
    [
        "https://vssps.dev.azure.com/o/_apis/x",
        "https://myorg.visualstudio.com/p/_apis/x",
        "https://dev.azure.com:443/o/x",
    ],
)
def test_accepts_known_ado_hosts(url: str) -> None:
    """Allows exact ADO service hosts and legacy org hosts."""
    response = _make_mock_response()
    response.content = b"x"
    with patch.object(requests.Session, "request", return_value=response):
        assert get_ado_url_bytes(requests.Session(), url) == b"x"


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("image/png", "image/png"),
        ("Text/HTML; charset=utf-8", "text/html"),
        (None, None),
    ],
)
def test_content_reports_normalised_media_type(
    header: str | None, expected: str | None
) -> None:
    """The ``Content-Type`` is lower-cased and stripped of parameters."""
    response = _make_mock_response()
    response.content = b"data"
    response.headers = {} if header is None else {"Content-Type": header}
    with patch.object(requests.Session, "request", return_value=response):
        result = get_ado_url_content(requests.Session(), "https://dev.azure.com/o/x")
    assert result.content == b"data"
    assert result.content_type == expected


def test_content_rejects_foreign_hosts() -> None:
    """The typed variant applies the same host allow-list."""
    session = MagicMock(spec=requests.Session)
    with pytest.raises(ValueError, match="Refusing"):
        get_ado_url_content(session, "https://evil.example.com/x")
    session.request.assert_not_called()
