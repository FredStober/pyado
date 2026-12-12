"""Tests for host, path-segment and organisation-name checks in pyado.raw._core."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import pytest
from pydantic import ValidationError

from pyado.raw import ApiCall
from pyado.raw._core import Segment, check_org_name, is_ado_url

BASE = "https://dev.azure.com/org/_apis"


@pytest.mark.parametrize(
    "url",
    [
        "https://dev.azure.com/o/x",
        "https://vstoken.dev.azure.com/guid",
        "https://myorg.visualstudio.com/p",
        "https://dev.azure.com:443/o",
    ],
)
def test_is_ado_url_accepts(url: str) -> None:
    """Known ADO hosts are accepted."""
    assert is_ado_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/x",
        "http://dev.azure.com/o",
        "https://dev.azure.com@evil.example.com/x",
        "https://user:pw@dev.azure.com/x",  # pragma: allowlist secret
        "https://dev.azure.com:8443/x",
        "https://dev.azure.com:bad/x",
        "https://x.westeurope.cloudapp.azure.com/x",
    ],
)
def test_is_ado_url_rejects(url: str) -> None:
    """Foreign hosts, odd ports and userinfo are rejected."""
    assert not is_ado_url(url)


def test_api_call_rejects_foreign_host() -> None:
    """An ApiCall cannot be pointed at a non-ADO host."""
    with pytest.raises(ValidationError, match="Refusing"):
        ApiCall(url="https://evil.example.com/_apis")


def test_with_host_rejects_foreign_host() -> None:
    """with_host cannot move the call to a non-ADO host."""
    with pytest.raises(ValidationError, match="Refusing"):
        ApiCall(url=BASE).with_host("evil.example.com")


def test_with_host_accepts_ado_host() -> None:
    """with_host still switches to another ADO service host."""
    call = ApiCall(url=BASE).with_host("vsrm.dev.azure.com")
    assert call.url.host == "vsrm.dev.azure.com"


@pytest.mark.parametrize("name", ["..", ".", "a/../b", "../../x", "a/./b"])
def test_build_call_rejects_dot_segments(name: str) -> None:
    """Dot segments in a string or Segment are refused."""
    call = ApiCall(url=BASE)
    with pytest.raises(ValueError, match="'\\.' or '\\.\\.'"):
        call.build_call(name)
    with pytest.raises(ValueError, match="'\\.' or '\\.\\.'"):
        call.build_call(Segment(name))


def test_build_call_keeps_dots_inside_names() -> None:
    """Names that merely contain dots are fine."""
    call = ApiCall(url=BASE).build_call("my.repo", "..hidden", "v1.0")
    assert str(call.url).endswith("/my.repo/..hidden/v1.0")


@pytest.mark.parametrize("name", ["myorg", "My-Org-1", "1abc", "a" * 50])
def test_check_org_name_accepts(name: str) -> None:
    """Valid organisation names pass unchanged."""
    assert check_org_name(name) == name


@pytest.mark.parametrize(
    "name", ["", "a/b", "a?b", "a#b", "..", "-abc", "a b", "a" * 51, "a\n"]
)
def test_check_org_name_rejects(name: str) -> None:
    """Names that could change the URL shape are refused."""
    with pytest.raises(ValueError, match="Invalid organisation name"):
        check_org_name(name)
