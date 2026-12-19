"""HTTP client infrastructure and shared primitive types for pyado.raw submodules."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import inspect
import os
import re
import time
import unicodedata
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from enum import Enum
from html.parser import HTMLParser
from typing import TYPE_CHECKING, Annotated, Any, Final, Literal, TypeAlias
from urllib.parse import quote, urlparse, urlsplit, urlunsplit
from uuid import UUID

if TYPE_CHECKING:
    from azure.core.credentials import TokenCredential

import requests
import requests.auth
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    TypeAdapter,
    field_validator,
)
from pydantic.networks import HttpUrl, UrlConstraints
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from pyado.exceptions import (
    AzureDevOpsAuthError,
    AzureDevOpsBadRequestError,
    AzureDevOpsConflictError,
    AzureDevOpsError,
    AzureDevOpsHttpError,
    AzureDevOpsNotFoundError,
    AzureDevOpsServerError,
    AzureDevOpsThrottledError,
)

__all__ = [
    "UNSET",
    "AccessToken",
    "AdoBaseModel",
    "AdoUrl",
    "ApiCall",
    "AzureDevOpsAuthError",
    "AzureDevOpsBadRequestError",
    "AzureDevOpsConflictError",
    "AzureDevOpsError",
    "AzureDevOpsHttpError",
    "AzureDevOpsNotFoundError",
    "AzureDevOpsServerError",
    "AzureDevOpsThrottledError",
    "HtmlTextFilter",
    "JsonPatchAdd",
    "JsonPatchRemove",
    "RetryPolicy",
    "Unset",
    "check_org_name",
    "get_session",
    "is_ado_url",
    "mount_retries",
]

_MAX_BMP_CODE_POINT = 0xFFFF

# `OAuth` scope for Azure DevOps
_ADO_GRAPH_SCOPE = "499b84ac-1321-427f-aa17-267ca6975798/.default"

# ADO redirects expired/invalid tokens to the login page (HTTP 200 after redirect).
# All three conditions must hold to avoid false positives.
_ADO_LOGIN_URL_MARKER = "microsoftonline.com"
_ADO_LOGIN_CONTENT_MARKERS = (b"Sign In", b"signin", b"login", b"<!DOCTYPE html")


def _is_login_redirect(response: requests.Response) -> bool:
    """Return True when the response is an ADO sign-in redirect.

    Args:
        response: The completed HTTP response.

    Returns:
        True if the URL, content-type, and body all indicate the ADO login page.
    """
    if _ADO_LOGIN_URL_MARKER not in response.url:
        return False
    if "text/html" not in response.headers.get("Content-Type", ""):
        return False
    return any(marker in response.content for marker in _ADO_LOGIN_CONTENT_MARKERS)


def _parse_retry_after(value: str | None) -> float | None:
    """Parse a ``Retry-After`` header: seconds or an HTTP date.

    Returns:
        The wait in seconds (never negative), or None if absent or unparsable.
    """
    if not value:
        return None
    with suppress(ValueError):
        return float(value)
    with suppress(TypeError, ValueError, IndexError):
        when = parsedate_to_datetime(value)
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        return max(0.0, (when - datetime.now(UTC)).total_seconds())
    return None


def _to_camel(s: str) -> str:
    parts = s.split("_")
    return parts[0] + "".join(word.capitalize() for word in parts[1:])


class AdoBaseModel(BaseModel):
    """Base model for Azure DevOps REST models."""

    model_config = ConfigDict(
        alias_generator=_to_camel,
        populate_by_name=True,
    )


_HTML_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "source",
        "track",
        "wbr",
    }
)


class HtmlTextFilter(HTMLParser):
    """Filter HTML error pages for useful text."""

    def __init__(self) -> None:
        """Construct the HTML text filter."""
        self.text = ""
        super().__init__()
        self._tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Add tags to the stack (void elements such as ``<br>`` are not)."""
        del attrs
        if tag not in _HTML_VOID_TAGS:
            self._tags.append(tag)

    def handle_endtag(self, tag: str) -> None:
        """Close *tag*, and any tag left open inside it.

        An end tag without a matching start tag is ignored: error pages are
        often sloppy HTML, and a filter for error messages must not raise.
        """
        if tag in self._tags:
            while self._tags.pop() != tag:
                pass

    def handle_data(self, data: str) -> None:
        """Add data if the tag context is correct."""
        if "style" in self._tags:
            return
        self.text = (self.text + " " + data.strip()).strip()


AccessToken: TypeAlias = str

#: Validated HTTPS URL accepted by ADO API calls (max 2048 characters).
AdoUrl: TypeAlias = Annotated[
    HttpUrl,
    UrlConstraints(
        max_length=2048,
        allowed_schemes=[
            "https",
        ],
    ),
]
_ADO_URL_ADAPTER: TypeAdapter[AdoUrl] = TypeAdapter(AdoUrl)


# Exact Azure DevOps service hosts.  A blanket ``*.azure.com`` match is unsafe:
# customers can register hosts such as ``x.region.cloudapp.azure.com``.
_ALLOWED_HOSTS = frozenset(
    {
        "dev.azure.com",
        "vssps.dev.azure.com",
        "vsaex.dev.azure.com",
        "vsrm.dev.azure.com",
        "vstmr.dev.azure.com",
        "vstoken.dev.azure.com",
        "almsearch.dev.azure.com",
        "auditservice.dev.azure.com",
        "app.vssps.visualstudio.com",
    }
)
# Legacy per-organisation hosts (``{org}.visualstudio.com``) are served by
# Microsoft, not by customers.
_ALLOWED_HOST_SUFFIXES = (".visualstudio.com",)
_HTTPS_PORT = 443


def is_ado_url(url: str) -> bool:
    """Return True for an ``https`` URL on an Azure DevOps host.

    This is the single gate that decides whether credentials may be sent to a
    URL: :class:`ApiCall` and :func:`~pyado.raw.get_ado_url_bytes` both use it.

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
    if parsed.scheme != "https" or port not in {None, _HTTPS_PORT}:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    return host in _ALLOWED_HOSTS or host.endswith(_ALLOWED_HOST_SUFFIXES)


# ADO organisation names: letters, digits and hyphens, starting with a letter or
# digit.  Anything else (``/``, ``?``, ``#``, ``..``) would change the URL shape.
_ORG_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}")


def check_org_name(name: str) -> str:
    """Validate an organisation name before it is placed in a URL.

    Args:
        name: Organisation name, e.g. ``"myorg"``.

    Returns:
        The unchanged *name*.

    Raises:
        ValueError: If *name* is not a valid Azure DevOps organisation name.
    """
    if not _ORG_NAME_PATTERN.fullmatch(name):
        err_msg = f"Invalid organisation name {name!r}"
        raise ValueError(err_msg)
    return name


def _check_path_segments(text: str) -> None:
    """Reject ``.`` and ``..`` path segments.

    Raises:
        ValueError: If *text* contains a dot segment that would let a name
            climb out of the intended endpoint.
    """
    if any(part in {".", ".."} for part in text.split("/")):
        err_msg = f"Path segment {text!r} contains '.' or '..'"
        raise ValueError(err_msg)


_HTTP_EXCEPTION_MAP: dict[int, type[AzureDevOpsHttpError]] = {
    400: AzureDevOpsBadRequestError,
    401: AzureDevOpsAuthError,
    403: AzureDevOpsAuthError,
    404: AzureDevOpsNotFoundError,
    409: AzureDevOpsConflictError,
    429: AzureDevOpsThrottledError,
}


class JsonPatchAdd(AdoBaseModel):
    """Type to store JSON patch information to add data."""

    op: Literal["add"] = "add"
    path: str
    value: Any


class JsonPatchRemove(AdoBaseModel):
    """Type to store JSON patch information to remove data."""

    op: Literal["remove"] = "remove"
    path: str


def _is_json_patch(value: Any | list[Any] | list[dict[str, str]]) -> bool:
    """Check if the value is a JSON patch.

    Returns:
        True if the value is a non-empty list of JSON patch operations; an
        empty list is an ordinary JSON body, not a patch.
    """
    if not isinstance(value, list) or not value:
        return False
    for item in value:
        if not isinstance(item, dict):
            return False
        if "op" not in item:
            return False
        if "path" not in item:
            return False
    return True


class _BearerAuth(requests.auth.AuthBase):
    """Auth handler that injects an ``Authorization: Bearer`` header."""

    def __init__(self, token: str) -> None:
        """Construct the auth handler.

        Args:
            token: OAuth bearer token string.
        """
        self._token = token

    def __call__(self, r: requests.PreparedRequest) -> requests.PreparedRequest:
        """Attach the Authorization header to the request.

        Returns:
            The modified PreparedRequest with the Authorization header set.
        """
        r.headers["Authorization"] = f"Bearer {self._token}"
        return r


def _setup_session(
    session: requests.Session,
    pat: str | None = None,
    bearer_token: str | None = None,
    azure_credentials: "TokenCredential | None" = None,
    *,
    trust_env: bool = False,
) -> requests.Session:
    """Configure *session* with auth and return it.

    Disables ``trust_env`` by default to prevent netrc credentials (which may
    contain a repo-scoped token) from overriding the explicitly supplied ADO
    token.  Pass ``trust_env=True`` to honour ``HTTPS_PROXY``,
    ``REQUESTS_CA_BUNDLE`` and ``SSL_CERT_FILE``.
    Falls back to the ``AZURE_DEVOPS_EXT_PAT`` environment variable when no
    other token source is provided.  If nothing is available, the session is
    returned unconfigured (auth remains whatever the caller set).

    Args:
        session: Session to configure in-place.
        pat: ADO personal access token.  Falls back to
            ``AZURE_DEVOPS_EXT_PAT``.
        bearer_token: Pre-acquired OAuth bearer token string.
        azure_credentials: Any azure-identity ``TokenCredential``.  A bearer
            token is acquired immediately using the ADO resource scope.
        trust_env: Let ``requests`` read proxy, CA-bundle and netrc settings
            from the environment.  Defaults to ``False``.

    Returns:
        The same session, configured with auth when a token source is found.
    """
    session.trust_env = trust_env
    if azure_credentials is not None:
        bearer_token = azure_credentials.get_token(_ADO_GRAPH_SCOPE).token
    if bearer_token is not None:
        session.auth = _BearerAuth(bearer_token)
        return session
    resolved_pat = pat or os.environ.get("AZURE_DEVOPS_EXT_PAT")
    if resolved_pat is not None:
        session.auth = requests.auth.HTTPBasicAuth("", resolved_pat)
    return session


def _get_content_type(*, has_data: bool, json_value: Any) -> str:
    """Get the appropriate content type.

    Returns:
        The MIME content type string for the request.
    """
    if has_data:
        return "application/octet-stream"
    if _is_json_patch(json_value):
        return "application/json-patch+json"
    return "application/json"


_MAX_QUERY_CHARS = 6000


def _batches(
    items: list[str], max_chars: int = _MAX_QUERY_CHARS
) -> Iterator[list[str]]:
    """Split *items* so each comma-joined batch fits into a URL query value.

    Yields:
        Non-empty lists whose joined length stays below *max_chars* (a single
        longer item still gets a batch of its own).
    """
    batch: list[str] = []
    size = 0
    for item in items:
        if batch and size + len(item) + 1 > max_chars:
            yield batch
            batch, size = [], 0
        batch.append(item)
        size += len(item) + 1
    if batch:
        yield batch


class Unset(Enum):
    """Type of :data:`UNSET`."""

    UNSET = "unset"

    def __repr__(self) -> str:
        """Return ``UNSET``."""
        return "UNSET"


UNSET: Final = Unset.UNSET
"""Marks an argument as not given, so that ``None`` can mean "clear the value".

Write models of PATCH endpoints are dumped with ``exclude_unset=True``: a
field that was never assigned is not sent, a field assigned ``None`` is sent as
JSON ``null`` (clears the value on the server).  Functions that build such a
model take ``UNSET`` as the "leave alone" default.
"""

_CONTINUATION_HEADER = "x-ms-continuationtoken"
_PAGE_RETRIES = 3
_MAX_RETRY_WAIT_SECONDS = 60.0


def _get_page(
    call: "ApiCall",
    path: "tuple[str | int | UUID | Segment, ...]",
    parameters: dict[str, int | str | bool],
    version: str | None,
    sleep: Callable[[float], None],
) -> tuple[Any, Any]:
    """Fetch one page, waiting out HTTP 429 (``Retry-After``) a few times.

    A throttled page is retried on its own, so pages already read are never
    fetched again.

    Returns:
        The ``(body, headers)`` of the page.
    """
    for attempt in range(_PAGE_RETRIES):
        try:
            body, headers = call.get(
                *path, parameters=parameters, version=version, with_headers=True
            )
        except AzureDevOpsThrottledError as ex:
            wait = ex.retry_after_seconds
            sleep(min(2.0**attempt if wait is None else wait, _MAX_RETRY_WAIT_SECONDS))
        else:
            return body, headers
    body, headers = call.get(
        *path, parameters=parameters, version=version, with_headers=True
    )
    return body, headers


def iter_pages(
    call: "ApiCall",
    *path: "str | int | UUID | Segment",
    parameters: dict[str, int | str | bool] | None = None,
    version: str | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> Iterator[Any]:
    """Yield the JSON body of every page of a continuation-token endpoint.

    Many list endpoints return one page and announce the next one in the
    ``x-ms-continuationtoken`` response header; the token is sent back as the
    ``continuationToken`` query parameter.  This follows it until the header
    is absent.  A throttled page (HTTP 429) is waited out and retried on its
    own, honouring ``Retry-After``.

    Args:
        call: ApiCall to request from.
        path: URL path segments, as for :meth:`ApiCall.get`.
        parameters: Query parameters of the first page.
        version: ``api-version``.
        sleep: Wait function, replaceable in tests.

    Yields:
        The parsed JSON body of each page.
    """
    token: str | None = None
    while True:
        page_parameters = dict(parameters or {})
        if token:
            page_parameters["continuationToken"] = token
        body, headers = _get_page(call, path, page_parameters, version, sleep)
        yield body
        token = headers.get(_CONTINUATION_HEADER)
        if not token:
            return


def iter_skip_pages(
    call: "ApiCall",
    *path: "str | int | UUID | Segment",
    parameters: dict[str, int | str | bool] | None = None,
    version: str | None = None,
    page_size: int = 100,
    top_name: str = "$top",
    skip_name: str = "$skip",
    sleep: Callable[[float], None] = time.sleep,
) -> Iterator[Any]:
    """Yield the JSON body of every page of a ``$top``/``$skip`` endpoint.

    Pages are requested with ``top_name=page_size`` and an increasing
    ``skip_name`` until a page without items comes back.  Stopping on an empty
    page (not on a short one) stays correct when the server caps the page size
    below *page_size*.  A page identical to the previous one also ends the
    listing: an endpoint that ignores the offset would otherwise repeat
    forever.  Throttled pages (HTTP 429) are retried on their own.

    Args:
        call: ApiCall to request from.
        path: URL path segments, as for :meth:`ApiCall.get`.
        parameters: Query parameters sent with every page.
        version: ``api-version``.
        page_size: Items requested per page.
        top_name: Name of the page-size parameter.
        skip_name: Name of the offset parameter.
        sleep: Wait function, replaceable in tests.

    Yields:
        The parsed JSON body of each non-empty page.
    """
    skip = 0
    previous: Any = None
    while True:
        page_parameters = dict(parameters or {})
        page_parameters[top_name] = page_size
        page_parameters[skip_name] = skip
        body, _ = _get_page(call, path, page_parameters, version, sleep)
        items = body.get("value") if isinstance(body, dict) else None
        if not items or body == previous:
            # An empty page ends the listing; a page equal to the last one
            # means the server ignores the offset, which would never end.
            return
        yield body
        previous = body
        skip += len(items)


_HTTP_TOO_MANY_REQUESTS = 429
_HTTP_SERVER_ERROR_MIN = 500
_HTTP_SERVER_ERROR_MAX = 599
_RETRYABLE_SERVER_STATUS = frozenset({502, 503, 504})
_MAX_ATTEMPTS = 3
_IDEMPOTENT_METHODS = frozenset({"GET", "PUT", "DELETE"})
_TRANSIENT_ERRORS = (
    ConnectionResetError,
    requests.exceptions.ConnectionError,
    requests.exceptions.ChunkedEncodingError,
)


def _tag_name_error(kind: str, name: str, forbidden: str) -> str | None:
    """Describe why ADO refuses or silently rewrites a tag or label name.

    Args:
        kind: What the name is (``"build tag"``, ``"pull request label"``), for
            the message.
        name: The name to check.
        forbidden: Characters the endpoint rejects.

    Returns:
        An error message, or ``None`` if the name is non-empty and holds no
        control character, no character outside the Basic Multilingual Plane
        (ADO drops or rejects it) and none of the *forbidden* characters.
    """
    bad = sorted(
        {
            char
            for char in name
            if char in forbidden
            or unicodedata.category(char) == "Cc"
            or ord(char) > _MAX_BMP_CODE_POINT
        }
    )
    if not name:
        return f"Invalid {kind} {name!r}: empty"
    if bad:
        return f"Invalid {kind} {name!r}: unsupported characters {bad!r}"
    return None


@dataclass(frozen=True)
class Segment:
    """A name that must stay exactly one URL path segment.

    :meth:`ApiCall.build_call` encodes a plain string but keeps its ``/`` (so
    ``"Sprint 1/Week 2"`` stays a two-level path).  Wrap a name that may itself
    contain ``/`` (a tag, a label) in ``Segment`` to encode the ``/`` as well.
    """

    name: str


class ApiCall(BaseModel):
    """Class to call Azure DevOps APIs.

    Pass a session from :func:`get_session` to authenticate requests.  When
    no session is provided a plain unauthenticated session is used.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    session: requests.Session = Field(default_factory=requests.Session)
    parameters: dict[str, int | str | bool] = {}
    timeout: PositiveInt = 10
    url: AdoUrl

    @field_validator("url")
    @classmethod
    def _check_host(cls, url: HttpUrl) -> HttpUrl:
        """Refuse hosts that are not Azure DevOps, so credentials never leave.

        Returns:
            The unchanged *url*.

        Raises:
            ValueError: If the host is not an Azure DevOps host.
        """
        if not is_ado_url(str(url)):
            err_msg = f"Refusing non-Azure DevOps URL: {url}"
            raise ValueError(err_msg)
        return url

    def build_call(
        self,
        *args: str | int | UUID | Segment,
        parameters: dict[str, int | str | bool] | None = None,
        version: str | None = None,
    ) -> "ApiCall":
        """Build API call from arguments.

        String segments are percent-encoded (``?``, ``#``, spaces, ``%``) so a
        name can never change the shape of the URL; a ``/`` inside a string is
        kept, so multi-segment paths such as classification paths still work.
        Wrap a name that may itself contain ``/`` in :class:`Segment`.
        Explicit *parameters* and *version* override inherited ones, and the
        caller's dict is never modified.

        Returns:
            A new ApiCall with the appended path and merged parameters.

        A ``.`` or ``..`` path component is refused with a :class:`ValueError`,
        because it could address a different endpoint.
        """
        for arg in args:
            _check_path_segments(arg.name if isinstance(arg, Segment) else str(arg))
        merged = {**self.parameters, **(parameters or {})}
        if version is not None:
            merged["api-version"] = version

        url_parts = [
            quote(arg.name, safe="")
            if isinstance(arg, Segment)
            else quote(str(arg), safe="/")
            for arg in args
        ]
        new_url = "/".join([self.url.unicode_string().rstrip("/"), *url_parts])
        return ApiCall(
            session=self.session,
            parameters=merged,
            timeout=self.timeout,
            url=_ADO_URL_ADAPTER.validate_python(new_url),
        )

    def with_host(self, host: str) -> "ApiCall":
        """Return a copy of this call that targets a different host.

        Some ADO services live on their own host (``vsrm.dev.azure.com`` for
        classic releases, ``auditservice.dev.azure.com`` for the audit log)
        but share the ``/{org}/{project}/_apis`` path layout of
        ``dev.azure.com``.  Session, parameters and timeout are kept.

        Args:
            host: Replacement host name, e.g. ``"vsrm.dev.azure.com"``.

        Returns:
            A new ApiCall with the same path on ``host``.
        """
        parts = urlsplit(self.url.unicode_string())
        new_url = urlunsplit(parts._replace(netloc=host))
        return ApiCall(
            session=self.session,
            parameters=self.parameters,
            timeout=self.timeout,
            url=_ADO_URL_ADAPTER.validate_python(new_url),
        )

    @staticmethod
    def _get_error_message(response: requests.Response) -> str:
        """Construct useful error message.

        Returns:
            A human-readable error message extracted from the response.
        """
        with suppress(Exception):
            error_message: str = response.json()["message"]
            return error_message
        error_message = repr(response.content)
        with suppress(Exception):
            html_filter = HtmlTextFilter()
            html_filter.feed(response.content.decode("utf-8"))
            error_message = repr(html_filter.text)
        return f"Invalid error response: {error_message}"

    @staticmethod
    def _parse_response(response: requests.Response, *, raw: bool = False) -> Any:
        """Parse API response from Azure DevOps.

        Returns:
            The parsed JSON response, raw bytes if raw is True, or None if empty.

        Raises:
            AzureDevOpsAuthError: If the response indicates an authentication failure.
            AzureDevOpsThrottledError: If the response is HTTP 429.
            ValueError: If the response body cannot be parsed as JSON.
        """
        try:
            response.raise_for_status()
        except Exception as ex:
            error_message = ApiCall._get_error_message(response)
            exc_class = _HTTP_EXCEPTION_MAP.get(
                response.status_code, AzureDevOpsHttpError
            )
            if exc_class is AzureDevOpsHttpError and (
                _HTTP_SERVER_ERROR_MIN <= response.status_code <= _HTTP_SERVER_ERROR_MAX
            ):
                exc_class = AzureDevOpsServerError
            if exc_class is AzureDevOpsThrottledError:
                retry_after_seconds = _parse_retry_after(
                    response.headers.get("Retry-After")
                )
                raise AzureDevOpsThrottledError(
                    response.status_code,
                    error_message,
                    retry_after_seconds=retry_after_seconds,
                ) from ex
            raise exc_class(response.status_code, error_message) from ex
        if _is_login_redirect(response):
            error_message = ApiCall._get_error_message(response)
            raise AzureDevOpsAuthError(response.status_code, error_message)
        if raw:
            return response.content
        if not response.content:  # Handle b'' return values
            return None
        try:
            return response.json()
        except Exception as ex:
            error_message = f"Invalid API response: {response.content!r}"
            raise ValueError(error_message) from ex

    @staticmethod
    def _request(
        method: str,
        api_call: "ApiCall",
        json: Any = None,
        data: Any = None,
        *,
        raw: bool = False,
        extra_headers: dict[str, str] | None = None,
        with_headers: bool = False,
    ) -> Any:
        """Helper function to interact with the Azure DevOps API.

        Returns:
            The parsed API response, or a ``(body, headers)`` tuple when
            ``with_headers`` is set.

        Raises:
            AzureDevOpsServerError: If a 5xx persists (or is not retryable).

        Idempotent methods (GET, PUT, DELETE) are retried when the connection
        is reset or the server answers 502, 503 or 504; POST and PATCH are
        sent exactly once because replaying them could repeat a side effect that
        already happened.

        A connection error that persists through every attempt propagates.
        """
        headers: dict[str, str] = {
            "Content-Type": _get_content_type(
                has_data=data is not None, json_value=json
            ),
        }
        if extra_headers is not None:
            headers.update(extra_headers)
        kwargs = {}
        if json is not None:
            kwargs = {"json": json}
        if data is not None:
            kwargs = {"data": data}
        attempts = _MAX_ATTEMPTS if method in _IDEMPOTENT_METHODS else 1

        def send() -> Any:
            response = api_call.session.request(
                method,
                headers=headers,
                params=api_call.parameters,
                timeout=api_call.timeout,
                url=api_call.url.unicode_string(),
                **kwargs,
            )
            body = ApiCall._parse_response(response, raw=raw)
            return (body, response.headers) if with_headers else body

        for _ in range(attempts - 1):
            try:
                return send()
            except _TRANSIENT_ERRORS:
                continue
            except AzureDevOpsServerError as ex:
                if ex.status_code not in _RETRYABLE_SERVER_STATUS:
                    raise
        return send()

    def get(
        self,
        *args: str | int | UUID | Segment,
        parameters: dict[str, int | str | bool] | None = None,
        version: str | None = None,
        with_headers: bool = False,
    ) -> Any:
        """Helper function to interact with the Azure DevOps API via GET.

        Returns:
            The parsed API response, or a ``(body, headers)`` tuple when
            ``with_headers`` is set.
        """
        api_call = self.build_call(*args, parameters=parameters, version=version)
        return ApiCall._request("GET", api_call, with_headers=with_headers)

    def get_raw(
        self,
        *args: str | int | UUID | Segment,
        parameters: dict[str, int | str | bool] | None = None,
        version: str | None = None,
    ) -> Any:
        """Helper function to interact with the Azure DevOps API via GET.

        Returns:
            The raw bytes content of the response.
        """
        api_call = self.build_call(*args, parameters=parameters, version=version)
        return ApiCall._request("GET", api_call, raw=True)

    def put(
        self,
        *args: str | int | UUID | Segment,
        parameters: dict[str, int | str | bool] | None = None,
        version: str | None = None,
        json: Any = None,
        data: Any = None,
        extra_headers: dict[str, str] | None = None,
        with_headers: bool = False,
    ) -> Any:
        """Helper function to interact with the Azure DevOps API via PUT.

        Returns:
            The parsed API response, or a ``(body, headers)`` tuple when
            ``with_headers`` is set.
        """
        api_call = self.build_call(*args, parameters=parameters, version=version)
        return ApiCall._request(
            "PUT",
            api_call,
            json=json,
            data=data,
            extra_headers=extra_headers,
            with_headers=with_headers,
        )

    def post(
        self,
        *args: str | int | UUID | Segment,
        parameters: dict[str, int | str | bool] | None = None,
        version: str | None = None,
        json: Any = None,
        data: Any = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        """Helper function to interact with the Azure DevOps API via POST.

        Returns:
            The parsed API response.
        """
        api_call = self.build_call(*args, parameters=parameters, version=version)
        return ApiCall._request(
            "POST", api_call, json=json, data=data, extra_headers=extra_headers
        )

    def patch(
        self,
        *args: str | int | UUID | Segment,
        parameters: dict[str, int | str | bool] | None = None,
        version: str | None = None,
        json: Any = None,
    ) -> Any:
        """Helper function to interact with the Azure DevOps API via PATCH.

        Returns:
            The parsed API response.
        """
        api_call = self.build_call(*args, parameters=parameters, version=version)
        return ApiCall._request("PATCH", api_call, json=json)

    def delete(
        self,
        *args: str | int | UUID | Segment,
        parameters: dict[str, int | str | bool] | None = None,
        version: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        """Helper function to interact with the Azure DevOps API via DELETE.

        Returns:
            The parsed API response.
        """
        api_call = self.build_call(*args, parameters=parameters, version=version)
        return ApiCall._request("DELETE", api_call, extra_headers=extra_headers)


@dataclass(frozen=True)
class RetryPolicy:
    """How a session retries throttled requests.

    HTTP 429 carries a ``Retry-After`` header, which is honoured (capped at
    *max_delay*).  A 429 is retried for every method, because the request was
    rejected before it did anything.  Connection errors that happen before a
    request is sent are retried as well.  Read errors and gateway errors
    (502/503/504) are *not* handled here: ``ApiCall`` itself retries those up
    to three times for GET, PUT and DELETE, and never replays POST or PATCH.

    Attributes:
        max_retries: Retries per request (not counting the first attempt).
        backoff_factor: Seconds for the first back-off; doubles each retry.
        max_delay: Longest wait between two attempts, ``Retry-After``
            included.
    """

    max_retries: int = 5
    backoff_factor: float = 0.5
    max_delay: float = 60.0


def mount_retries(session: requests.Session, policy: RetryPolicy) -> requests.Session:
    """Make *session* retry throttled requests according to *policy*.

    Replaces the adapter for ``https://`` URLs.  With ``raise_on_status`` off,
    an exhausted retry surfaces as the usual
    :class:`~pyado.exceptions.AzureDevOpsThrottledError` (with
    ``retry_after_seconds``), not as ``requests.exceptions.RetryError``.

    Returns:
        The same session.
    """
    options: dict[str, Any] = {
        "total": policy.max_retries,
        "read": 0,
        "status_forcelist": (_HTTP_TOO_MANY_REQUESTS,),
        "allowed_methods": None,
        "backoff_factor": policy.backoff_factor,
        "backoff_max": policy.max_delay,
        "respect_retry_after_header": True,
        "raise_on_status": False,
    }
    if "retry_after_max" in inspect.signature(Retry.__init__).parameters:
        options["retry_after_max"] = policy.max_delay
    session.mount("https://", HTTPAdapter(max_retries=Retry(**options)))
    return session


def get_session(
    pat: str | None = None,
    bearer_token: str | None = None,
    azure_credentials: "TokenCredential | None" = None,
    *,
    trust_env: bool = False,
) -> requests.Session:
    """Return a new session configured via :func:`_setup_session`.

    Args:
        pat: ADO personal access token.  Falls back to
            ``AZURE_DEVOPS_EXT_PAT``.
        bearer_token: Pre-acquired OAuth bearer token string.
        azure_credentials: Any azure-identity ``TokenCredential``.  A bearer
            token is acquired immediately using the ADO resource scope.
        trust_env: Let ``requests`` read proxy, CA-bundle and netrc settings
            from the environment.  Defaults to ``False``.

    Returns:
        A new requests.Session configured with the supplied credentials.
    """
    return _setup_session(
        requests.Session(),
        pat=pat,
        bearer_token=bearer_token,
        azure_credentials=azure_credentials,
        trust_env=trust_env,
    )


class _IdentityRef(AdoBaseModel):
    """Minimal identity reference as returned across ADO REST responses."""

    id: str
    display_name: str
    unique_name: str | None = None
    url: AdoUrl | None = None
    image_url: AdoUrl | None = None
