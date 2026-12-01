"""Helpers shared by the build-page integration tests."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import uuid

_PREFIX = "pyado-it-"


def _suffix() -> str:
    return uuid.uuid4().hex[:8]
