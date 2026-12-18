"""Module with AzureDevOps exceptions."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

__all__ = [
    "AzureDevOpsAuthError",
    "AzureDevOpsBadRequestError",
    "AzureDevOpsConflictError",
    "AzureDevOpsError",
    "AzureDevOpsHttpError",
    "AzureDevOpsNotFoundError",
    "AzureDevOpsRefUpdateError",
    "AzureDevOpsServerError",
    "AzureDevOpsSessionError",
    "AzureDevOpsThrottledError",
]


class AzureDevOpsError(Exception):
    """Base class for all Azure DevOps errors raised by pyado."""


class AzureDevOpsHttpError(AzureDevOpsError):
    """An HTTP error response from the Azure DevOps REST API.

    Attributes:
        status_code: The HTTP status code returned by the API.
        message: The error message extracted from the response body.
    """

    def __init__(self, status_code: int, message: str) -> None:
        """Construct the error.

        Args:
            status_code: HTTP status code.
            message: Human-readable error message from the API.
        """
        super().__init__(status_code, message)
        self.status_code = status_code
        self.message = message

    def __str__(self) -> str:
        """Return the message prefixed with the HTTP status code.

        Returns:
            ``"HTTP <status>: <message>"``.
        """
        return f"HTTP {self.status_code}: {self.message}"


class AzureDevOpsAuthError(AzureDevOpsHttpError):
    """HTTP 401 or 403 from the Azure DevOps API (authentication/authorisation)."""


class AzureDevOpsNotFoundError(AzureDevOpsHttpError):
    """HTTP 404 from the Azure DevOps API (resource not found)."""


class AzureDevOpsConflictError(AzureDevOpsHttpError):
    """HTTP 409 from the Azure DevOps API (conflict with current state)."""


class AzureDevOpsBadRequestError(AzureDevOpsHttpError):
    """HTTP 400 from the Azure DevOps API (malformed or invalid request)."""


class AzureDevOpsServerError(AzureDevOpsHttpError):
    """HTTP 5xx from the Azure DevOps API (server-side failure).

    ``502``, ``503`` and ``504`` are usually transient; idempotent calls
    (GET, PUT, DELETE) are retried on them automatically.
    """


class AzureDevOpsRefUpdateError(AzureDevOpsError):
    """A git ref update was rejected although the HTTP request succeeded.

    ``POST .../refs`` answers HTTP 200 and reports the outcome of each ref
    update in the response body, e.g. ``updateStatus: forcePushRequired``
    when the caller lacks the permission to delete a branch.

    Attributes:
        ref_name: Full name of the ref whose update failed.
        update_status: The ``updateStatus`` value reported by the API.
    """

    def __init__(self, ref_name: str, update_status: str) -> None:
        """Construct the error.

        Args:
            ref_name: Full name of the ref whose update failed.
            update_status: The ``updateStatus`` value reported by the API.
        """
        super().__init__(ref_name, update_status)
        self.ref_name = ref_name
        self.update_status = update_status

    def __str__(self) -> str:
        """Return a readable description of the failed update.

        Returns:
            ``"Update of '<ref>' failed: <status>"``.
        """
        return f"Update of {self.ref_name!r} failed: {self.update_status}"


class AzureDevOpsSessionError(AzureDevOpsError):
    """A timeline session refused an operation before sending a request.

    Raised when the operation could not work: the hierarchy would not be
    drawn by the portal, the System token has expired or is missing, a record
    cannot be found, or the id belongs to a native record.  No HTTP request
    was made, so retrying without changing the call cannot succeed.
    """


class AzureDevOpsThrottledError(AzureDevOpsHttpError):
    """HTTP 429 from the Azure DevOps API (rate limited).

    Attributes:
        retry_after_seconds: Value of the response's ``Retry-After``
            header, in seconds, or None if the server did not send
            one. Callers should wait at least this long before
            retrying.
    """

    def __init__(
        self,
        status_code: int,
        message: str,
        retry_after_seconds: float | None = None,
    ) -> None:
        """Construct the error.

        Args:
            status_code: HTTP status code (429).
            message: Human-readable error message from the API.
            retry_after_seconds: Server-provided cooldown, if any.
        """
        super().__init__(status_code, message)
        self.args = (status_code, message, retry_after_seconds)
        self.retry_after_seconds = retry_after_seconds
