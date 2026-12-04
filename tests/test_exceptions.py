"""Tests for pyado.exceptions."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import pickle  # ruff: ignore[suspicious-pickle-import]

import pytest

from pyado import (
    AzureDevOpsAuthError,
    AzureDevOpsHttpError,
    AzureDevOpsRefUpdateError,
    AzureDevOpsThrottledError,
)


class TestHttpErrors:
    @staticmethod
    def test_str_contains_status_and_message() -> None:
        """``str(exc)`` carries the HTTP status as well as the message."""
        assert str(AzureDevOpsHttpError(404, "no such item")) == (
            "HTTP 404: no such item"
        )

    @staticmethod
    @pytest.mark.parametrize("error_type", [AzureDevOpsHttpError, AzureDevOpsAuthError])
    def test_survives_pickle(error_type: type[AzureDevOpsHttpError]) -> None:
        """Errors cross process boundaries (e.g. process pools) intact."""
        restored = pickle.loads(pickle.dumps(error_type(403, "denied")))  # ruff: ignore[suspicious-pickle-usage]
        assert type(restored) is error_type
        assert (restored.status_code, restored.message) == (403, "denied")

    @staticmethod
    def test_throttled_error_survives_pickle() -> None:
        """The retry hint is kept when a throttling error is pickled."""
        restored = pickle.loads(  # ruff: ignore[suspicious-pickle-usage]
            pickle.dumps(AzureDevOpsThrottledError(429, "slow down", 12.5))
        )
        assert isinstance(restored, AzureDevOpsThrottledError)
        assert restored.retry_after_seconds == pytest.approx(12.5)
        assert restored.status_code == 429

    @staticmethod
    def test_throttled_error_without_retry_hint_survives_pickle() -> None:
        """A missing Retry-After header stays ``None`` after pickling."""
        restored = pickle.loads(  # ruff: ignore[suspicious-pickle-usage]
            pickle.dumps(AzureDevOpsThrottledError(429, "slow down"))
        )
        assert restored.retry_after_seconds is None


class TestRefUpdateError:
    @staticmethod
    def test_str_and_pickle() -> None:
        """The message is readable and the error survives pickling."""
        exc = AzureDevOpsRefUpdateError("refs/heads/x", "forcePushRequired")
        assert str(exc) == "Update of 'refs/heads/x' failed: forcePushRequired"
        restored = pickle.loads(pickle.dumps(exc))  # ruff: ignore[suspicious-pickle-usage]
        assert isinstance(restored, AzureDevOpsRefUpdateError)
        assert (restored.ref_name, restored.update_status) == (
            "refs/heads/x",
            "forcePushRequired",
        )
