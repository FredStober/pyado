"""Authenticated download of Azure DevOps-hosted URLs."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

from typing import cast
from urllib.parse import urlparse

import requests

from pyado.raw._core import _ADO_URL_ADAPTER, ApiCall

__all__ = ["get_ado_url_bytes"]

# Exact Azure DevOps service hosts.  A blanket ``*.azure.com`` match is unsafe:
# customers can register hosts such as ``x.region.cloudapp.azure.com``.
_ALLOWED_HOSTS = frozenset(
    {
        "dev.azure.com",
        "vssps.dev.azure.com",
        "vsrm.dev.azure.com",
        "vstmr.dev.azure.com",
        "almsearch.dev.azure.com",
        "auditservice.dev.azure.com",
        "app.vssps.visualstudio.com",
    }
)
# Legacy per-organisation hosts (``{org}.visualstudio.com``) are served by
# Microsoft, not by customers.
_ALLOWED_HOST_SUFFIXES = (".visualstudio.com",)


def _is_allowed(url: str) -> bool:
    """Return True for an ``https`` URL on an Azure DevOps host.

    Args:
        url: Absolute URL to check.

    Returns:
        True if scheme, host, port and userinfo are all acceptable.
    """
    try:
        parsed = urlparse(url)
        port = parsed.port
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or port not in {None, 443}:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    return host in _ALLOWED_HOSTS or host.endswith(_ALLOWED_HOST_SUFFIXES)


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
    if not _is_allowed(url):
        error_message = f"Refusing to send credentials to non-Azure DevOps URL: {url}"
        raise ValueError(error_message)
    api_call = ApiCall(session=session, url=_ADO_URL_ADAPTER.validate_python(url))
    return cast("bytes", api_call.get_raw())
