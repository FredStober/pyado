"""Authenticated download of Azure DevOps-hosted URLs."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from dataclasses import dataclass
from typing import cast

import requests

from pyado.raw._core import _ADO_URL_ADAPTER, ApiCall, is_ado_url

__all__ = ["DownloadedContent", "get_ado_url_bytes", "get_ado_url_content"]


def get_ado_url_bytes(session: requests.Session, url: str) -> bytes:
    """Download an absolute Azure DevOps URL using the authenticated session.

    Work item descriptions, comments and wiki pages embed absolute URLs
    (inline images, attachments).  This helper fetches them with the session's
    credentials.  To avoid leaking the credentials to third parties the URL
    host must be a known Azure DevOps service host (``dev.azure.com`` and its
    service subdomains, or ``*.visualstudio.com``).

    Args:
        session: Authenticated session (from :func:`~pyado.raw.get_session`).
        url: Absolute ``https`` URL to download.

    Returns:
        The response body.

    Raises:
        ValueError: If the URL is not an ``https`` URL on an Azure DevOps host.
    """
    if not is_ado_url(url):
        error_message = f"Refusing to send credentials to non-Azure DevOps URL: {url}"
        raise ValueError(error_message)
    api_call = ApiCall(session=session, url=_ADO_URL_ADAPTER.validate_python(url))
    return cast("bytes", api_call.get_raw())


@dataclass(frozen=True)
class DownloadedContent:
    """A downloaded body together with the media type the server reported.

    Attributes:
        content: The response body.
        content_type: The ``Content-Type`` header without parameters
            (``"image/png"``), or ``None`` if the server sent none.
    """

    content: bytes
    content_type: str | None


def get_ado_url_content(session: requests.Session, url: str) -> DownloadedContent:
    """Download an Azure DevOps URL and report its media type.

    Same host restrictions as :func:`get_ado_url_bytes`.

    Args:
        session: Authenticated session (from :func:`~pyado.raw.get_session`).
        url: Absolute ``https`` URL to download.

    Returns:
        The body and its ``Content-Type`` (parameters such as ``charset``
        removed).

    Raises:
        ValueError: If the URL is not an ``https`` URL on an Azure DevOps host.
    """
    if not is_ado_url(url):
        error_message = f"Refusing to send credentials to non-Azure DevOps URL: {url}"
        raise ValueError(error_message)
    api_call = ApiCall(session=session, url=_ADO_URL_ADAPTER.validate_python(url))
    body, headers = ApiCall._request(  # ruff: ignore[private-member-access]
        "GET", api_call, raw=True, with_headers=True
    )
    header = headers.get("Content-Type")
    content_type = header.split(";", 1)[0].strip().lower() if header else None
    return DownloadedContent(content=cast("bytes", body), content_type=content_type)
