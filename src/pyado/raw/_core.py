"""HTTP client infrastructure and shared primitive types for pyado.raw submodules."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import os
import re
import unicodedata
from contextlib import suppress
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import TYPE_CHECKING, Annotated, Any, Literal, TypeAlias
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

from pyado.exceptions import (
    AzureDevOpsAuthError,
    AzureDevOpsBadRequestError,
    AzureDevOpsConflictError,
    AzureDevOpsError,
    AzureDevOpsHttpError,
    AzureDevOpsNotFoundError,
    AzureDevOpsThrottledError,
)

__all__ = [
    "AccessToken",
    "AdoUrl",
    "ApiCall",
    "AzureDevOpsAuthError",
    "AzureDevOpsBadRequestError",
    "AzureDevOpsConflictError",
    "AzureDevOpsError",
    "AzureDevOpsHttpError",
    "AzureDevOpsNotFoundError",
    "AzureDevOpsThrottledError",
    "HtmlTextFilter",
    "JsonPatchAdd",
    "JsonPatchRemove",
    "check_org_name",
    "get_session",
    "is_ado_url",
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


def _to_camel(s: str) -> str:
    parts = s.split("_")
    return parts[0] + "".join(word.capitalize() for word in parts[1:])


class AdoBaseModel(BaseModel):
    """Base model for Azure DevOps REST models."""

    model_config = ConfigDict(
        alias_generator=_to_camel,
        populate_by_name=True,
    )


class HtmlTextFilter(HTMLParser):
    """Filter HTML error pages for useful text."""

    def __init__(self) -> None:
        """Construct the HTML text filter."""
        self.text = ""
        super().__init__()
        self._tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Add tags to the stack."""
        del attrs
        self._tags.append(tag)

    def handle_endtag(self, tag: str) -> None:
        """Remove tags from the stack.

        Raises:
            ValueError: If the closing tag does not match the open tag.
        """
        if self._tags.pop() != tag:
            err_msg = "Invalid end tag!"
            raise ValueError(err_msg)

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
        True if the value is a list of JSON patch operations, False otherwise.
    """
    if not isinstance(value, list):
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
) -> requests.Session:
    """Configure *session* with auth and return it.

    Disables ``trust_env`` to prevent netrc credentials (which may contain a
    repo-scoped token) from overriding the explicitly supplied ADO token.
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

    Returns:
        The same session, configured with auth when a token source is found.
    """
    session.trust_env = False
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
            if exc_class is AzureDevOpsThrottledError:
                retry_after_seconds = None
                with suppress(ValueError, TypeError):
                    retry_after_seconds = float(response.headers.get("Retry-After", ""))
                raise AzureDevOpsThrottledError(
                    response.status_code,
                    error_message,
                    retry_after_seconds=retry_after_seconds,
                ) from ex
            raise exc_class(response.status_code, error_message) from ex
        if raw:
            return response.content
        if not response.content:  # Handle b'' return values
            return None
        if _is_login_redirect(response):
            error_message = ApiCall._get_error_message(response)
            raise AzureDevOpsAuthError(response.status_code, error_message)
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

        Idempotent methods (GET, PUT, DELETE) are retried when the connection
        is reset; POST and PATCH are sent exactly once because replaying them
        could repeat a side effect that already happened.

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
            with suppress(*_TRANSIENT_ERRORS):
                return send()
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


def get_session(
    pat: str | None = None,
    bearer_token: str | None = None,
    azure_credentials: "TokenCredential | None" = None,
) -> requests.Session:
    """Return a new session configured via :func:`_setup_session`.

    Args:
        pat: ADO personal access token.  Falls back to
            ``AZURE_DEVOPS_EXT_PAT``.
        bearer_token: Pre-acquired OAuth bearer token string.
        azure_credentials: Any azure-identity ``TokenCredential``.  A bearer
            token is acquired immediately using the ADO resource scope.

    Returns:
        A new requests.Session configured with the supplied credentials.
    """
    return _setup_session(
        requests.Session(),
        pat=pat,
        bearer_token=bearer_token,
        azure_credentials=azure_credentials,
    )


class _IdentityRef(AdoBaseModel):
    """Minimal identity reference as returned across ADO REST responses."""

    id: str
    display_name: str
    unique_name: str | None = None
    url: AdoUrl | None = None
    image_url: AdoUrl | None = None
